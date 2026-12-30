"""Create pgvector storage; fail clearly if the extension is unavailable."""

from sqlalchemy import text

from app.db import engine
from app.db.rag_entities import RagRebuildEntity
from scripts.migrate_rag_documents import migrate as migrate_documents


def migrate() -> None:
    if engine.dialect.name != "postgresql":
        raise RuntimeError("Vector migration requires PostgreSQL with pgvector installed")
    migrate_documents()
    RagRebuildEntity.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        try:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        except Exception as exc:
            raise RuntimeError("pgvector extension is unavailable; install it before indexing") from exc
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS rag_chunk_embedding (
                chunk_id VARCHAR(80) PRIMARY KEY REFERENCES rag_chunk(id),
                embedding vector(1024) NOT NULL,
                model VARCHAR(80) NOT NULL,
                content_sha256 VARCHAR(64) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_rag_chunk_embedding_cosine
            ON rag_chunk_embedding USING hnsw (embedding vector_cosine_ops)
        """))


if __name__ == "__main__":
    migrate()
    print("pgvector knowledge index is ready")
