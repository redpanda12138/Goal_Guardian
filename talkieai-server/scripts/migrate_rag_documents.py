"""Create additive draft knowledge tables without altering existing records."""

from app.db import engine
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity


def migrate() -> None:
    RagDocumentEntity.__table__.create(bind=engine, checkfirst=True)
    RagDocumentVersionEntity.__table__.create(bind=engine, checkfirst=True)
    RagChunkEntity.__table__.create(bind=engine, checkfirst=True)
    RagIngestionJobEntity.__table__.create(bind=engine, checkfirst=True)


if __name__ == "__main__":
    migrate()
    print("Draft knowledge tables are ready")
