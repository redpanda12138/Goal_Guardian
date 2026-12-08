"""PostgreSQL vector storage restricted to current published knowledge."""

import hashlib
import json
import math
from typing import Any, Dict, List, Sequence

from sqlalchemy import text
from sqlalchemy.orm import Session


_UPSERT = text("""
    INSERT INTO rag_chunk_embedding (chunk_id, embedding, model, content_sha256)
    VALUES (:chunk_id, CAST(:embedding AS vector(1024)), :model, :content_sha256)
    ON CONFLICT (chunk_id) DO UPDATE SET
      embedding = EXCLUDED.embedding, model = EXCLUDED.model,
      content_sha256 = EXCLUDED.content_sha256, created_at = CURRENT_TIMESTAMP
""")

_NEAREST = text("""
    SELECT c.id AS chunk_id, c.content, c.heading_path, v.id AS version_id,
           d.id AS document_id, d.title, d.publisher, d.source_url,
           1 - (e.embedding <=> CAST(:embedding AS vector(1024))) AS similarity
    FROM rag_chunk_embedding e
    JOIN rag_chunk c ON c.id = e.chunk_id
    JOIN rag_document_version v ON v.id = c.version_id
    JOIN rag_document d ON d.id = v.document_id
    WHERE v.status = 'PUBLISHED'
      AND d.current_version_id = v.id
      AND d.archived_at IS NULL
      AND c.excluded = FALSE
      AND e.model = :model
      AND e.content_sha256 = c.content_sha256
    ORDER BY e.embedding <=> CAST(:embedding AS vector(1024)), c.id
    LIMIT :limit
""")


def _vector_literal(vector: Sequence[float]) -> str:
    if (isinstance(vector, (str, bytes)) or len(vector) != 1024
            or any(isinstance(value, bool) or not isinstance(value, (int, float))
                   or not math.isfinite(value) for value in vector)):
        raise ValueError("Expected a finite 1024-dimensional vector")
    return json.dumps([float(value) for value in vector], separators=(",", ":"))


class PgVectorStore:
    def __init__(self, db: Session, model: str = "embedding-3") -> None:
        if db.bind is None or db.bind.dialect.name != "postgresql":
            raise RuntimeError("pgvector storage requires PostgreSQL")
        if model != "embedding-3":
            raise ValueError("Unsupported embedding model")
        self.db = db
        self.model = model

    def upsert(self, chunk_id: str, content_sha256: str, vector: Sequence[float]) -> None:
        if not chunk_id or len(chunk_id) > 80:
            raise ValueError("Invalid chunk ID")
        if len(content_sha256) != 64 or any(char not in "0123456789abcdef" for char in content_sha256):
            raise ValueError("Invalid chunk content hash")
        self.db.execute(_UPSERT, {
            "chunk_id": chunk_id, "content_sha256": content_sha256,
            "embedding": _vector_literal(vector), "model": self.model,
        })

    def nearest(self, query: str, vector: Sequence[float], *, limit: int = 20,
                min_similarity: float = 0.30) -> List[Dict[str, Any]]:
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("limit must be between 1 and 20")
        if not isinstance(min_similarity, (int, float)) or not 0 <= min_similarity <= 1:
            raise ValueError("min_similarity must be between zero and one")
        rows = self.db.execute(_NEAREST, {
            "embedding": _vector_literal(vector), "model": self.model,
            "limit": limit,
        }).mappings().all()
        results = []  # type: List[Dict[str, Any]]
        for row in rows:
            similarity = row["similarity"]
            if similarity is None or not math.isfinite(similarity) or similarity < min_similarity:
                continue
            source_id = row["chunk_id"]
            retrieval_id = "retrieval-" + hashlib.sha256(
                (query + "\n" + source_id).encode("utf-8")
            ).hexdigest()[:24]
            results.append({
                "retrieval_id": retrieval_id, "source_id": source_id,
                "content": row["content"][:1200], "score": min(1.0, similarity),
                "metadata": {
                    "document_id": row["document_id"], "version_id": row["version_id"],
                    "chunk_id": source_id, "title": row["title"],
                    "publisher": row["publisher"], "source_url": row["source_url"],
                    "heading_path": row["heading_path"], "context_role": "untrusted_data",
                },
            })
        return results
