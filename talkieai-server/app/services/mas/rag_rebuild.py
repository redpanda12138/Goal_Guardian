"""Refresh published vectors in one PostgreSQL transaction."""

import datetime

from sqlalchemy import text

from app.db.rag_entities import RagRebuildEntity
from app.services.mas.embedding_provider import ZhipuEmbeddingProvider
from app.services.mas.pgvector_store import PgVectorStore


_LIVE = text("""
    SELECT c.id, c.content_sha256, c.heading_path, c.content
    FROM rag_document d
    JOIN rag_document_version v ON d.current_version_id=v.id AND v.document_id=d.id
    JOIN rag_chunk c ON c.version_id=v.id
    WHERE d.archived_at IS NULL AND v.status='PUBLISHED'
      AND v.reviewed_by IS NOT NULL AND NOT c.excluded
    ORDER BY c.id
""")


def process_rebuild(db, provider_factory=ZhipuEmbeddingProvider):
    # The lock is the claim. A crashed worker releases it and rolls back all writes.
    job = (db.query(RagRebuildEntity).filter_by(status="QUEUED")
           .with_for_update(skip_locked=True).first())
    if job is None:
        return None
    try:
        with db.begin_nested():
            rows = db.execute(_LIVE).all()
            if not rows:
                raise ValueError("EMPTY_CORPUS")
            provider = provider_factory()
            store = PgVectorStore(db)
            for offset in range(0, len(rows), 32):
                batch = rows[offset:offset + 32]
                vectors = provider.embed_batch([
                    "\n".join(filter(None, (row.heading_path, row.content))) for row in batch
                ])
                if len(vectors) != len(batch):
                    raise ValueError("INVALID_BATCH")
                for row, vector in zip(batch, vectors):
                    if not any(vector):
                        raise ValueError("ZERO_VECTOR")
                    store.upsert(row.id, row.content_sha256, vector)
            # Freeze publication only for the final comparison and commit.
            db.execute(text("LOCK TABLE rag_document IN SHARE MODE"))
            if rows != db.execute(_LIVE).all():
                raise ValueError("CORPUS_CHANGED")
        job.status = "SUCCEEDED"
        job.chunk_count = len(rows)
    except Exception as exc:
        job.status = "FAILED"
        job.error_code = str(exc) if str(exc) in {
            "EMPTY_CORPUS", "CORPUS_CHANGED", "INVALID_BATCH", "ZERO_VECTOR"
        } else "REBUILD_FAILED"
    job.finished_at = datetime.datetime.now()
    job_id = job.id
    db.commit()
    return job_id
