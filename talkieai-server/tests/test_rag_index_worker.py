"""Indexing must stage only approved versions and preserve a live older version."""

import os
import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SQL_ECHO", "false")
os.environ.setdefault("TOKEN_SECRET", "test-secret")
os.environ.setdefault("TOKEN_EXPIRE_TIME", "3600")

from app.db import Base  # noqa: E402
from app.db.rag_entities import (  # noqa: E402
    RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity,
)
from app.services.mas.rag_index_worker import process_one  # noqa: E402


class Provider:
    def embed_batch(self, texts):
        assert len(texts) == 1 and "Walking" in texts[0]
        return [[0.1] * 1024]


class Store:
    def __init__(self, writes):
        self.writes = writes

    def upsert(self, chunk_id, content_hash, vector):
        self.writes.append((chunk_id, content_hash, len(vector)))


def test_worker_stages_new_version_without_replacing_live_version():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(RagDocumentEntity(id="doc", title="Guide", language="en", publisher="Clinic",
                                 created_by="author", current_version_id="old"))
        db.add_all([
            RagDocumentVersionEntity(id="old", document_id="doc", version_number=1,
                                     markdown_content="old", content_sha256="a" * 64,
                                     status="PUBLISHED", created_by="author"),
            RagDocumentVersionEntity(id="new", document_id="doc", version_number=2,
                                     markdown_content="new", content_sha256="b" * 64,
                                     status="APPROVED", created_by="author", reviewed_by="reviewer"),
        ])
        db.add(RagChunkEntity(id="chunk_12345678", version_id="new", position=0,
                              heading_path="Walking", content="Walk slowly", content_sha256="c" * 64))
        db.add(RagIngestionJobEntity(id="job1", version_id="new", requested_by="reviewer", status="QUEUED"))
        db.commit()
        writes = []
        result = process_one(db, provider_factory=Provider, store_factory=lambda _db: Store(writes))
        assert result == "job1"
        assert db.get(RagDocumentVersionEntity, "new").status == "STAGED"
        assert db.get(RagDocumentVersionEntity, "old").status == "PUBLISHED"
        assert db.get(RagDocumentEntity, "doc").current_version_id == "old"
        assert db.get(RagIngestionJobEntity, "job1").status == "SUCCEEDED"
        assert writes == [("chunk_12345678", "c" * 64, 1024)]
        assert process_one(db, provider_factory=Provider, store_factory=lambda _db: Store(writes)) is None
    engine.dispose()


def test_failed_index_can_retry_without_publishing():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(RagDocumentEntity(id="doc", title="Guide", language="en", publisher="Clinic", created_by="author"))
        db.add(RagDocumentVersionEntity(id="new", document_id="doc", version_number=1,
                                        markdown_content="new", content_sha256="b" * 64,
                                        status="APPROVED", created_by="author", reviewed_by="reviewer"))
        db.add(RagChunkEntity(id="chunk_12345678", version_id="new", position=0,
                              heading_path="Walking", content="Walk slowly", content_sha256="c" * 64))
        db.add(RagIngestionJobEntity(id="job1", version_id="new", requested_by="reviewer", status="QUEUED"))
        db.commit()

        def fail_provider():
            raise RuntimeError("secret must not enter the job error")

        assert process_one(db, provider_factory=fail_provider) == "job1"
        assert db.get(RagDocumentVersionEntity, "new").status == "INDEXING_FAILED"
        assert db.get(RagDocumentEntity, "doc").current_version_id is None
        assert db.get(RagIngestionJobEntity, "job1").error_code == "RuntimeError"
        db.add(RagIngestionJobEntity(id="job2", version_id="new", requested_by="reviewer", status="QUEUED"))
        db.commit()
        assert process_one(db, provider_factory=Provider, store_factory=lambda _db: Store([])) == "job2"
        assert db.get(RagDocumentVersionEntity, "new").status == "STAGED"
    engine.dispose()


def test_abandoned_running_job_is_reclaimed_and_staged():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(RagDocumentEntity(id="doc", title="Guide", language="en", publisher="Clinic", created_by="author"))
        db.add(RagDocumentVersionEntity(id="new", document_id="doc", version_number=1,
                                        markdown_content="new", content_sha256="b" * 64,
                                        status="INDEXING", created_by="author", reviewed_by="reviewer"))
        db.add(RagChunkEntity(id="chunk_12345678", version_id="new", position=0,
                              heading_path="Walking", content="Walk slowly", content_sha256="c" * 64))
        db.add(RagIngestionJobEntity(
            id="job1", version_id="new", requested_by="reviewer", status="RUNNING", attempts=1,
            started_at=datetime.datetime.now() - datetime.timedelta(hours=2)))
        db.commit()
        assert process_one(db, provider_factory=Provider, store_factory=lambda _db: Store([])) == "job1"
        job = db.get(RagIngestionJobEntity, "job1")
        assert job.status == "SUCCEEDED" and job.attempts == 2
        assert db.get(RagDocumentVersionEntity, "new").status == "STAGED"
        assert db.get(RagDocumentEntity, "doc").current_version_id is None
    engine.dispose()
