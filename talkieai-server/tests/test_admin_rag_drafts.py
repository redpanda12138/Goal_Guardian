"""Draft knowledge lifecycle and reviewer boundary regression checks."""

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SQL_ECHO", "false")
os.environ.setdefault("TOKEN_SECRET", "test-secret")
os.environ.setdefault("TOKEN_EXPIRE_TIME", "3600")

from app.api.admin_rag_routes import MAX_MARKDOWN_BYTES, NewDocument, NewVersion, router  # noqa: E402
from app.core.admin_auth import get_admin_identity  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.db.account_entities import AccountEntity  # noqa: E402
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity  # noqa: E402
from app.db.sys_entities import AdminAuditEntity  # noqa: E402
from app.services.mas.markdown_chunks import split_markdown  # noqa: E402


@pytest.fixture
def rag_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            AccountEntity(id="author", username="author", status="ACTIVE", access_role="ADMIN"),
            AccountEntity(id="reviewer", username="reviewer", status="ACTIVE", access_role="ADMIN"),
            AccountEntity(id="user", username="user", status="ACTIVE", access_role="USER"),
        ])
        db.commit()
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    principal = {"id": "user"}

    def session_override():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = session_override
    app.dependency_overrides[get_admin_identity] = lambda: (principal["id"], 0)
    with TestClient(app) as client:
        yield client, principal, engine
    engine.dispose()


def test_markdown_split_preserves_heading_and_limits_size():
    chunks = split_markdown("# Health\n\n" + ("A sentence. " * 240))
    assert len(chunks) > 1
    assert all(0 < len(content) <= 1000 and heading == "Health" for heading, content in chunks)
    assert chunks[0][1][-80:] in chunks[1][1]


def test_markdown_upload_limit_is_two_megabytes_of_utf8():
    content = "a" * MAX_MARKDOWN_BYTES
    assert NewVersion(markdown_content=content).markdown_content == content
    for model, fields in (
        (NewVersion, {}),
        (NewDocument, {"title": "Guide", "language": "en", "publisher": "Clinic"}),
    ):
        with pytest.raises(ValidationError):
            model(markdown_content=content + "a", **fields)
        with pytest.raises(ValidationError):
            model(markdown_content="中" * (MAX_MARKDOWN_BYTES // 3 + 1), **fields)


def test_file_upload_preserves_review_and_version_workflow(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag/uploads/documents"
    metadata = {"title": "Walking guide", "language": "en", "publisher": "Clinic"}
    file = {"file": ("walking.md", b"# Walking\n\nStart slowly.", "text/markdown")}
    assert client.post(path, data=metadata, files=file).status_code == 403

    principal["id"] = "author"
    created = client.post(path, data=metadata, files=file)
    assert created.status_code == 201, created.text
    document_id = created.json()["document"]["id"]
    assert created.json()["version"]["markdown_content"] == "# Walking\n\nStart slowly."

    next_path = f"{path}/{document_id}/versions"
    newer = client.post(next_path, files={
        "file": ("walking.MD", b"# Walking\n\nContinue gradually.", "text/plain")})
    assert newer.status_code == 201, newer.text
    assert newer.json()["version_number"] == 2
    assert client.post(next_path, files={
        "file": ("walking.md", b"# Walking\n\nContinue gradually.", "text/plain")}).status_code == 409
    with Session(engine) as db:
        assert db.query(RagDocumentEntity).count() == 1
        assert db.query(RagDocumentVersionEntity).count() == 2
        assert db.query(AdminAuditEntity).count() == 2


@pytest.mark.parametrize("name,content,media_type,status", [
    ("guide.txt", b"# Walking\n\nStart slowly.", "text/plain", 422),
    ("guide.md", b"# Walking\n\nStart slowly.", "application/pdf", 415),
    ("guide.md", b"# Walking\n\n\xff", "text/markdown", 422),
    ("guide.md", b"# Walking\n\n\x00", "text/markdown", 422),
    ("guide.md", b"# Walking\n\n" + b"a" * MAX_MARKDOWN_BYTES, "text/markdown", 413),
], ids=["extension", "media-type", "encoding", "binary", "size"])
def test_file_upload_rejects_invalid_files_without_persisting(rag_client, name, content, media_type, status):
    client, principal, engine = rag_client
    principal["id"] = "author"
    response = client.post("/api/v1/admin/rag/uploads/documents", data={
        "title": "Walking guide", "language": "en", "publisher": "Clinic",
    }, files={"file": (name, content, media_type)})
    assert response.status_code == status, response.text
    with Session(engine) as db:
        assert db.query(RagDocumentEntity).count() == 0
        assert db.query(AdminAuditEntity).count() == 0


def test_document_source_links_require_http_without_embedded_credentials(rag_client):
    client, principal, engine = rag_client
    principal["id"] = "author"
    metadata = {"title": "Walking guide", "language": "en", "publisher": "Clinic"}
    markdown = "# Walking\n\nStart slowly."
    for source_url in (
        "javascript:alert(1)", "data:text/html,unsafe",
        "https://user:secret@example.com/guide", "https://example.com:invalid/guide",
        "https://example.com/guide\n", "https://example .com/guide", "https://exa<mple.com/guide",
    ):
        json_response = client.post("/api/v1/admin/rag/documents", json={
            **metadata, "source_url": source_url, "markdown_content": markdown,
        })
        assert json_response.status_code == 422, json_response.text
        upload_response = client.post("/api/v1/admin/rag/uploads/documents", data={
            **metadata, "source_url": source_url,
        }, files={"file": ("guide.md", markdown.encode(), "text/markdown")})
        assert upload_response.status_code == 422, upload_response.text
    with Session(engine) as db:
        assert db.query(RagDocumentEntity).count() == 0
    accepted = client.post("/api/v1/admin/rag/documents", json={
        **metadata, "source_url": "https://example.com/guide", "markdown_content": markdown,
    })
    assert accepted.status_code == 201, accepted.text
    assert accepted.json()["document"]["source_url"] == "https://example.com/guide"


def test_json_knowledge_inputs_reject_null_bytes(rag_client):
    client, principal, _ = rag_client
    principal["id"] = "author"
    path = "/api/v1/admin/rag"
    payload = dict(title="Guide", language="en", publisher="Clinic", markdown_content="Start slowly.")
    for field in ("title", "publisher", "markdown_content"):
        invalid = {**payload, field: "text\x00more"}
        assert client.post(path + "/documents", json=invalid).status_code == 422
    assert client.get(path + "/documents").json()["total"] == 0
    created = client.post(path + "/documents", json=payload).json()
    versions = path + "/documents/" + created["document"]["id"] + "/versions"
    version = path + "/versions/" + created["version"]["id"]
    chunk = client.get(version + "/chunks").json()["items"][0]
    bad = "text\x00more"
    assert client.post(versions, json={"markdown_content": bad}).status_code == 422
    assert client.patch(path + "/chunks/" + chunk["id"], json={"content": bad}).status_code == 422
    assert client.post(path + "/retrieve-test", json={"query": bad}).status_code == 422
    principal["id"] = "reviewer"
    assert client.post(version + "/approve", json={"note": bad}).status_code == 422


def test_draft_lifecycle_requires_independent_reviewer(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag"
    payload = {"title": "Walking guide", "language": "en", "publisher": "Clinic",
               "markdown_content": "# Walking\n\nStart slowly and increase gradually."}
    assert client.post(path + "/documents", json=payload).status_code == 403
    principal["id"] = "author"
    created = client.post(path + "/documents", json=payload)
    assert created.status_code == 201, created.text
    document_id = created.json()["document"]["id"]
    version_id = created.json()["version"]["id"]
    duplicate = client.post(path + "/documents/" + document_id + "/versions", json={
        "markdown_content": payload["markdown_content"]})
    assert duplicate.status_code == 409
    assert "version 1" in duplicate.json()["detail"]
    chunks = client.get(path + "/versions/" + version_id + "/chunks").json()["items"]
    assert chunks[0]["heading_path"] == "Walking"
    assert client.post(path + "/versions/" + version_id + "/approve", json={}).status_code == 409
    changed = client.patch(path + "/chunks/" + chunks[0]["id"], json={"content": "Reviewed safe text"})
    assert changed.status_code == 200, changed.text
    principal["id"] = "reviewer"
    approved = client.post(path + "/versions/" + version_id + "/approve", json={"note": "Source checked"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert client.patch(path + "/chunks/" + chunks[0]["id"], json={"excluded": True}).status_code == 409
    principal["id"] = "author"
    newer = client.post(path + "/documents/" + document_id + "/versions", json={
        "markdown_content": "# Walking\n\nUpdated advice."})
    assert newer.status_code == 201, newer.text
    assert newer.json()["version_number"] == 2
    assert client.get(path + "/documents/" + document_id).json()["versions"][0]["status"] == "DRAFT"
    with Session(engine) as db:
        assert db.query(RagDocumentEntity).count() == 1
        assert db.query(RagDocumentVersionEntity).count() == 2
        assert db.query(RagChunkEntity).count() == 2
        assert db.query(AdminAuditEntity).count() == 4


def test_invalid_and_excluded_drafts_cannot_be_approved(rag_client):
    client, principal, _engine = rag_client
    path = "/api/v1/admin/rag"
    principal["id"] = "author"
    payload = {"title": "Source", "language": "en", "publisher": "Publisher",
               "markdown_content": "# Heading only"}
    assert client.post(path + "/documents", json=payload).status_code == 422
    payload["markdown_content"] = "# Guide\n\nUseful paragraph."
    created = client.post(path + "/documents", json=payload).json()
    version_id = created["version"]["id"]
    chunk_id = client.get(path + "/versions/" + version_id + "/chunks").json()["items"][0]["id"]
    assert client.patch(path + "/chunks/" + chunk_id, json={"excluded": True}).status_code == 200
    principal["id"] = "reviewer"
    assert client.post(path + "/versions/" + version_id + "/approve", json={}).status_code == 409


def test_rag_document_migration_is_idempotent(monkeypatch):
    from scripts import migrate_rag_documents

    engine = create_engine("sqlite:///:memory:")
    monkeypatch.setattr(migrate_rag_documents, "engine", engine)
    migrate_rag_documents.migrate()
    migrate_rag_documents.migrate()
    names = set(inspect(engine).get_table_names())
    assert {"rag_document", "rag_document_version", "rag_chunk", "rag_ingestion_job"}.issubset(names)
    engine.dispose()
