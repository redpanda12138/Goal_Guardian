"""Retrieve only current, reviewed knowledge with bounded hybrid ranking."""

import hashlib
from typing import Callable, List

from sqlalchemy.orm import Session

from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagRuntimeConfigEntity
from app.services.mas.embedding_provider import ZhipuEmbeddingProvider
from app.services.mas.pgvector_store import PgVectorStore
from mas.common.hybrid_retriever import fuse_results
from mas.common.lexical_retriever import LexicalRetriever


DEFAULT_SETTINGS = {
    "lexical_candidates": 20, "vector_candidates": 20,
    "lexical_weight": 0.5, "vector_weight": 0.5,
    "minimum_similarity": 0.3, "rrf_constant": 60,
}


def retrieve_published(
    db: Session, query: str, *, top_k: int = 3,
    provider_factory: Callable[[], ZhipuEmbeddingProvider] = ZhipuEmbeddingProvider,
    store_factory: Callable[[Session], PgVectorStore] = PgVectorStore,
) -> List[dict]:
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        raise ValueError("Query must contain 1 to 1000 characters")
    if type(top_k) is not int or not 1 <= top_k <= 5:
        raise ValueError("top_k must be between 1 and 5")

    settings_row = db.get(RagRuntimeConfigEntity, 1)
    settings = {key: getattr(settings_row, key) if settings_row is not None else value
                for key, value in DEFAULT_SETTINGS.items()}
    rows = (db.query(RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity)
            .join(RagDocumentVersionEntity, RagChunkEntity.version_id == RagDocumentVersionEntity.id)
            .join(RagDocumentEntity, RagDocumentVersionEntity.document_id == RagDocumentEntity.id)
            .filter(RagDocumentVersionEntity.status == "PUBLISHED",
                    RagDocumentEntity.current_version_id == RagDocumentVersionEntity.id,
                    RagDocumentEntity.archived_at.is_(None),
                    RagChunkEntity.excluded.is_(False))
            .order_by(RagDocumentEntity.id, RagChunkEntity.position).all())
    documents = [{
        "source_id": chunk.id, "approved": True,
        "content": chunk.content,
        "metadata": {
            "document_id": document.id, "version_id": version.id,
            "chunk_id": chunk.id, "title": document.title,
            "publisher": document.publisher, "source_url": document.source_url,
            "heading_path": chunk.heading_path,
        },
    } for chunk, document, version in rows]
    allowed = {item["source_id"]: item for item in documents}
    lexical = LexicalRetriever(documents).search(query, top_k=settings["lexical_candidates"])
    if not documents:
        return []
    try:
        raw_vector = store_factory(db).nearest(
            query, provider_factory().embed_batch([query])[0],
            limit=settings["vector_candidates"], min_similarity=settings["minimum_similarity"])
        vector = []
        for item in raw_vector:
            source = allowed.get(item.get("source_id"))
            if source is None:
                continue
            source_id = source["source_id"]
            vector.append({
                "source_id": source_id,
                "retrieval_id": "retrieval-" + hashlib.sha256(
                    (query + "\n" + source_id).encode("utf-8")).hexdigest()[:24],
                "content": source["content"][:1200],
                "score": item["score"],
                "metadata": dict(source["metadata"]),
            })
    except Exception:
        # The reviewed lexical corpus stays usable during embedding or vector outages.
        vector = []
    return fuse_results(lexical, vector, top_k=top_k,
                        lexical_weight=settings["lexical_weight"],
                        vector_weight=settings["vector_weight"],
                        rrf_constant=settings["rrf_constant"])
