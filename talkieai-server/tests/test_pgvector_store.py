"""Vector boundary checks without requiring a local PostgreSQL service."""

import pytest

from app.services.mas.pgvector_store import PgVectorStore, _vector_literal


class Dialect:
    name = "postgresql"


class Bind:
    dialect = Dialect()


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class Database:
    bind = Bind()

    def __init__(self, rows=None):
        self.calls = []
        self.rows = rows or []

    def execute(self, statement, parameters):
        self.calls.append((str(statement), parameters))
        return Rows(self.rows)


def test_vector_store_rejects_invalid_vectors_and_dialects():
    with pytest.raises(ValueError):
        _vector_literal([0.1] * 1023)
    with pytest.raises(ValueError):
        _vector_literal([float("nan")] * 1024)
    db = Database()
    db.bind.dialect.name = "sqlite"
    try:
        with pytest.raises(RuntimeError):
            PgVectorStore(db)
    finally:
        db.bind.dialect.name = "postgresql"


def test_nearest_filters_similarity_and_limits_to_published_current_version():
    row = {"chunk_id": "chunk_12345678", "content": "Approved passage", "heading_path": "Health",
           "version_id": "version_12345678", "document_id": "document_12345678", "title": "Guide",
           "publisher": "Clinic", "source_url": None, "similarity": 0.72}
    db = Database([row, dict(row, chunk_id="chunk_87654321", similarity=0.12)])
    results = PgVectorStore(db).nearest("walking", [0.1] * 1024)
    assert len(results) == 1
    assert results[0]["source_id"] == "chunk_12345678"
    assert results[0]["metadata"]["version_id"] == "version_12345678"
    assert results[0]["metadata"]["context_role"] == "untrusted_data"
    sql, params = db.calls[0]
    assert "v.status = 'PUBLISHED'" in sql
    assert "d.current_version_id = v.id" in sql
    assert "d.archived_at IS NULL" in sql
    assert params["limit"] == 20


def test_upsert_binds_vector_and_content_hash():
    db = Database()
    PgVectorStore(db).upsert("chunk_12345678", "a" * 64, [0.1] * 1024)
    _sql, params = db.calls[0]
    assert params["chunk_id"] == "chunk_12345678"
    assert params["model"] == "embedding-3"
    assert params["embedding"].startswith("[0.1,")
