"""Create additive draft knowledge tables without altering existing records."""

from sqlalchemy import text

from app.db import engine
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity, RagRuntimeConfigEntity, RagRetrievalMetricEntity


def migrate() -> None:
    RagDocumentEntity.__table__.create(bind=engine, checkfirst=True)
    RagDocumentVersionEntity.__table__.create(bind=engine, checkfirst=True)
    RagChunkEntity.__table__.create(bind=engine, checkfirst=True)
    RagIngestionJobEntity.__table__.create(bind=engine, checkfirst=True)
    RagRuntimeConfigEntity.__table__.create(bind=engine, checkfirst=True)
    RagRetrievalMetricEntity.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO rag_runtime_config
                (id, lexical_candidates, vector_candidates, lexical_weight,
                 vector_weight, minimum_similarity, rrf_constant, updated_at)
            SELECT 1, 20, 20, 0.5, 0.5, 0.3, 60, CURRENT_TIMESTAMP
            WHERE NOT EXISTS (SELECT 1 FROM rag_runtime_config WHERE id = 1)
            ON CONFLICT (id) DO NOTHING
        """))


if __name__ == "__main__":
    migrate()
    print("Draft knowledge tables are ready")
