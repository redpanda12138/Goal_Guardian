"""Claim one approved version and stage its vectors without publishing it."""

import datetime
from typing import Callable, Optional

from sqlalchemy.orm import Session

from app.db.rag_entities import RagChunkEntity, RagDocumentVersionEntity, RagIngestionJobEntity
from app.services.mas.embedding_provider import ZhipuEmbeddingProvider
from app.services.mas.pgvector_store import PgVectorStore

STALE_AFTER = datetime.timedelta(hours=1)


def _recover_stale(db: Session) -> None:
    cutoff = datetime.datetime.now() - STALE_AFTER
    jobs = (db.query(RagIngestionJobEntity)
            .filter(RagIngestionJobEntity.status == "RUNNING",
                    RagIngestionJobEntity.started_at < cutoff)
            .order_by(RagIngestionJobEntity.started_at)
            .limit(10).with_for_update(skip_locked=True).all())
    if not jobs:
        return
    for job in jobs:
        version = db.query(RagDocumentVersionEntity).filter_by(id=job.version_id).with_for_update().first()
        if version is not None and version.status == "INDEXING":
            version.status = "INDEXING_FAILED"
        job.status = "QUEUED"
        job.error_code = "WORKER_TIMEOUT"
        job.started_at = None
    db.commit()


def _owned_job(db: Session, job_id: str, attempt: int) -> Optional[RagIngestionJobEntity]:
    job = (db.query(RagIngestionJobEntity).filter_by(id=job_id)
           .with_for_update().populate_existing().first())
    if job is None or job.status != "RUNNING" or job.attempts != attempt:
        return None
    return job


def process_one(
    db: Session,
    provider_factory: Callable[[], ZhipuEmbeddingProvider] = ZhipuEmbeddingProvider,
    store_factory: Callable[[Session], PgVectorStore] = PgVectorStore,
) -> Optional[str]:
    """Return claimed job ID, or None when queue is empty; failures remain retryable."""
    _recover_stale(db)
    job = (db.query(RagIngestionJobEntity).filter_by(status="QUEUED")
           .order_by(RagIngestionJobEntity.created_at, RagIngestionJobEntity.id)
           .with_for_update(skip_locked=True).first())
    if job is None:
        return None
    version = db.query(RagDocumentVersionEntity).filter_by(id=job.version_id).with_for_update().first()
    if version is None or version.status not in ("APPROVED", "INDEXING_FAILED"):
        job.status = "FAILED"
        job.error_code = "VERSION_NOT_APPROVED"
        job.finished_at = datetime.datetime.now()
        db.commit()
        return job.id
    job.status = "RUNNING"
    job.attempts += 1
    job.started_at = datetime.datetime.now()
    version.status = "INDEXING"
    db.commit()
    job_id = job.id
    version_id = version.id
    attempt = job.attempts

    try:
        chunks = (db.query(RagChunkEntity).filter_by(version_id=version_id, excluded=False)
                  .order_by(RagChunkEntity.position).all())
        if not chunks:
            raise ValueError("No included chunks")
        provider = provider_factory()
        vectors = []
        for start in range(0, len(chunks), 32):
            batch = chunks[start:start + 32]
            texts = ["\n".join(part for part in (chunk.heading_path, chunk.content) if part)
                     for chunk in batch]
            vectors.extend(provider.embed_batch(texts))
        if len(vectors) != len(chunks):
            raise ValueError("Embedding count mismatch")
        job = _owned_job(db, job_id, attempt)
        if job is None:
            db.rollback()
            return job_id
        store = store_factory(db)
        for chunk, vector in zip(chunks, vectors):
            store.upsert(chunk.id, chunk.content_sha256, vector)
        version = db.get(RagDocumentVersionEntity, version_id)
        version.status = "STAGED"
        job.status = "SUCCEEDED"
        job.finished_at = datetime.datetime.now()
        job.error_code = None
        db.commit()
    except Exception as exc:
        db.rollback()
        job = _owned_job(db, job_id, attempt)
        if job is None:
            db.rollback()
            return job_id
        version = db.get(RagDocumentVersionEntity, version_id)
        version.status = "INDEXING_FAILED"
        job.status = "FAILED"
        job.error_code = type(exc).__name__[:80]
        job.finished_at = datetime.datetime.now()
        db.commit()
    return job_id
