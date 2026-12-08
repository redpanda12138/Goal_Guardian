"""Only the current published version may cross the retrieval boundary."""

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
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagRuntimeConfigEntity  # noqa: E402
from app.services.mas.published_knowledge_retrieval import retrieve_published  # noqa: E402


class Provider:
    def embed_batch(self, texts):
        return [[0.1] * 1024]


class VectorStore:
    def nearest(self, query, vector, *, limit, min_similarity):
        assert query == "walking" and limit == 20 and min_similarity == 0.3
        return [{"source_id": "chunk_current", "retrieval_id": "retrieval-vector-12345678",
                 "content": "SPOOFED CONTENT", "score": 0.9,
                 "metadata": {"context_role": "untrusted_data", "title": "Spoofed"}},
                {"source_id": "chunk_draft", "retrieval_id": "retrieval-vector-87654321",
                 "content": "Walking draft.", "score": 0.8, "metadata": {}}]


def test_hybrid_retrieval_uses_only_current_published_chunks():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for doc_id, current, archived in (("doc", "new", None), ("archived", "arc", datetime.datetime.now())):
            db.add(RagDocumentEntity(id=doc_id, title="Guide", language="en", publisher="Clinic",
                                     created_by="author", current_version_id=current, archived_at=archived))
        for version_id, doc_id, number, status in (("old", "doc", 1, "SUPERSEDED"),
                                                   ("new", "doc", 2, "PUBLISHED"),
                                                   ("draft", "doc", 3, "DRAFT"),
                                                   ("arc", "archived", 1, "PUBLISHED")):
            db.add(RagDocumentVersionEntity(id=version_id, document_id=doc_id, version_number=number,
                                            markdown_content="text", content_sha256="a" * 64,
                                            status=status, created_by="author", reviewed_by="reviewer"))
        for chunk_id, version_id, text, excluded in (
                ("chunk_old", "old", "Walking old advice.", False),
                ("chunk_current", "new", "Walking slowly helps.", False),
                ("chunk_excluded", "new", "Walking excluded.", True),
                ("chunk_draft", "draft", "Walking draft.", False),
                ("chunk_archived", "arc", "Walking archived.", False)):
            db.add(RagChunkEntity(id=chunk_id, version_id=version_id, position=0 if not excluded else 1,
                                  heading_path="Walking", content=text, content_sha256="b" * 64,
                                  excluded=excluded))
        db.commit()
        result = retrieve_published(db, "walking", provider_factory=Provider,
                                    store_factory=lambda _db: VectorStore())
        assert [item["source_id"] for item in result] == ["chunk_current"]
        assert result[0]["content"] == "Walking slowly helps."
        assert result[0]["metadata"]["title"] == "Guide"
        assert result[0]["metadata"]["retrieval_mode"] == "HYBRID"
        assert result[0]["metadata"]["context_role"] == "untrusted_data"
        def unavailable():
            raise RuntimeError("embedding down")
        degraded = retrieve_published(db, "walking", provider_factory=unavailable,
                                       store_factory=lambda _db: VectorStore())
        assert [item["source_id"] for item in degraded] == ["chunk_current"]
        assert degraded[0]["metadata"]["retrieval_mode"] == "LEXICAL_DEGRADED"
        db.add(RagRuntimeConfigEntity(
            id=1, lexical_candidates=1, vector_candidates=2,
            lexical_weight=1.0, vector_weight=0.0,
            minimum_similarity=0.8, rrf_constant=10,
        ))
        db.commit()
        seen = []

        class ConfiguredStore:
            def nearest(self, query, vector, *, limit, min_similarity):
                seen.append((limit, min_similarity))
                return []

        configured = retrieve_published(db, "walking", provider_factory=Provider,
                                       store_factory=lambda _db: ConfiguredStore())
        assert seen == [(2, 0.8)]
        assert [item["source_id"] for item in configured] == ["chunk_current"]
    engine.dispose()
