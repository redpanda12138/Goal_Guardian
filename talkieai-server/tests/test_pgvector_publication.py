"""Set RAG_TEST_DATABASE_URL to a dedicated local PostgreSQL with vector installed."""

import os
from contextlib import nullcontext
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session


class FixedEmbedding:
    def embed_batch(self, texts):
        return [[1.0] + [0.0] * 1023 for _ in texts]


def test_pgvector_publication(monkeypatch):
    url = os.getenv("RAG_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set RAG_TEST_DATABASE_URL to run the pgvector integration test")
    engine = create_engine(url)
    assert engine.dialect.name == "postgresql" and engine.url.host in ("127.0.0.1", "::1")
    monkeypatch.setenv("DATABASE_URL", url)
    from app.api import admin_rag_routes as api
    from app.db.sys_entities import AdminAuditEntity
    from app.services.mas.rag_index_worker import process_one
    from app.services.mas.rag_rebuild import process_rebuild
    from app.services.mas.published_knowledge_retrieval import retrieve_published
    from scripts import migrate_rag_documents, migrate_rag_vector_index

    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            schema = "probe_" + uuid4().hex
            conn.execute(text(f"CREATE SCHEMA {schema}"))
            conn.execute(text(f"SET LOCAL search_path TO {schema}"))
            with monkeypatch.context() as patch:
                patch.setattr(migrate_rag_documents, "engine", conn)
                patch.setattr(migrate_rag_vector_index, "engine", conn)
                # Both migration scripts expect Engine.begin() to yield a connection.
                patch.setattr(conn, "begin", lambda: nullcontext(conn))
                migrate_rag_documents.migrate()
                AdminAuditEntity.__table__.create(conn)
                conn.execute(text(f"SET LOCAL search_path TO {schema}, public"))
                migrate_rag_vector_index.migrate()
                migrate_rag_vector_index.migrate()
            with Session(bind=conn, autoflush=False) as db:
                author = SimpleNamespace(id="author")
                reviewer = SimpleNamespace(id="reviewer")
                doc = api.create_document(api.NewDocument(
                    title="Example", language="en", publisher="Test",
                    markdown_content="Walking outdoors"), db, author)
                vid = doc["version"]["id"]
                api.approve_version(vid, api.Approval(), db, reviewer)
                job = api.enqueue_index(vid, db, reviewer)
                assert process_one(db, FixedEmbedding) == job["id"]
                assert api.preview_staged(vid, api.RetrievalTest(query="walking"), db, reviewer)["items"]
                assert not retrieve_published(db, "walking", provider_factory=FixedEmbedding)
                api.publish_version(vid, db, reviewer)
                hits = retrieve_published(db, "unrelated", provider_factory=FixedEmbedding)
                assert [hit["metadata"]["version_id"] for hit in hits] == [vid]
                draft = api.create_version(doc["document"]["id"], api.NewVersion(
                    markdown_content="Cycling outdoors"), db, author)
                with pytest.raises(HTTPException) as rejected:
                    api.publish_version(draft["id"], db, reviewer)
                assert rejected.value.status_code == 409
                rebuild = api.queue_rebuild(db, reviewer)
                with pytest.raises(HTTPException) as duplicate:
                    api.queue_rebuild(db, reviewer)
                assert duplicate.value.status_code == 409
                assert process_rebuild(db, FixedEmbedding) == rebuild["id"]
                status = api.rebuild_status(db, reviewer)
                assert status["status"] == "SUCCEEDED" and status["chunk_count"] == 1
                assert process_rebuild(db, FixedEmbedding) is None

                class ChangedEmbedding:
                    def embed_batch(self, texts):
                        return [[0.0, 1.0] + [0.0] * 1022 for _ in texts]

                api.queue_rebuild(db, reviewer)
                from app.services.mas.pgvector_store import PgVectorStore
                original = PgVectorStore.upsert

                def fail_after_write(store, *args):
                    original(store, *args)
                    raise RuntimeError("provider secret")

                with monkeypatch.context() as patch:
                    patch.setattr(PgVectorStore, "upsert", fail_after_write)
                    process_rebuild(db, ChangedEmbedding)
                status = api.rebuild_status(db, reviewer)
                assert status["status"] == "FAILED" and status["error_code"] == "REBUILD_FAILED"
                hits = retrieve_published(db, "cycling", provider_factory=FixedEmbedding)
                assert [hit["metadata"]["version_id"] for hit in hits] == [vid]
        finally:
            transaction.rollback()
