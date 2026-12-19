"""Administrator authorization and feedback audit regression tests."""

import os
import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SQL_ECHO", "false")
os.environ.setdefault("TOKEN_SECRET", "test-secret")
os.environ.setdefault("TOKEN_EXPIRE_TIME", "3600")

from app.api.admin_routes import router  # noqa: E402
from app.core.admin_auth import get_admin_identity  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.db.account_entities import AccountEntity  # noqa: E402
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity, RagRetrievalMetricEntity  # noqa: E402
from app.db.sys_entities import AdminAuditEntity, FeedbackEntity  # noqa: E402


@pytest.fixture
def admin_client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            AccountEntity(id="admin", username="admin", status="ACTIVE", access_role="ADMIN"),
            AccountEntity(id="user", username="user", status="ACTIVE", access_role="USER"),
            AccountEntity(id="disabled", username="disabled", status="ACTIVE",
                          access_role="ADMIN", admin_disabled_at=datetime.datetime.now()),
            FeedbackEntity(account_id="user", content="Original report", contact="contact"),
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


def test_admin_routes_reject_user_and_disabled_admin(admin_client):
    client, principal, _engine = admin_client
    for path in ("/api/v1/admin/me", "/api/v1/admin/feedback", "/api/v1/admin/audit"):
        assert client.get(path).status_code == 403
    principal["id"] = "disabled"
    assert client.get("/api/v1/admin/me").status_code == 403
    principal["id"] = "admin"
    assert client.get("/api/v1/admin/me").json()["role"] == "ADMIN"


def test_feedback_update_keeps_original_and_writes_audit(admin_client):
    client, principal, engine = admin_client
    principal["id"] = "admin"
    result = client.patch("/api/v1/admin/feedback/1", json={
        "status": "RESOLVED", "admin_note": "Reviewed"
    })
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "RESOLVED"
    assert client.get("/api/v1/admin/feedback?status=RESOLVED").json()["total"] == 1
    audit = client.get("/api/v1/admin/audit").json()["items"]
    assert audit[0]["action"] == "feedback.update"
    assert audit[0]["change_summary"] == "status,admin_note"
    with Session(engine) as db:
        item = db.get(FeedbackEntity, 1)
        assert item.content == "Original report"
        assert item.account_id == "user"
        assert db.query(AdminAuditEntity).count() == 1


def test_feedback_search_combines_content_contact_status_and_pagination(admin_client):
    client, principal, engine = admin_client
    principal["id"] = "admin"
    with Session(engine) as db:
        db.add_all([
            FeedbackEntity(account_id="user", content="Walking reminder", contact="alice@example.com", status="PENDING"),
            FeedbackEntity(account_id="user", content="WALKING progress", contact="bob@example.com", status="RESOLVED"),
            FeedbackEntity(account_id="user", content="Sleep report", contact="user%name@example.com", status="PENDING"),
        ])
        db.commit()
    path = "/api/v1/admin/feedback"
    first = client.get(path, params={"q": "walking", "page_size": 1})
    assert first.status_code == 200, first.text
    assert first.json()["total"] == 2
    assert len(first.json()["items"]) == 1
    second = client.get(path, params={"q": "walking", "page": 2, "page_size": 1})
    assert second.json()["total"] == 2
    assert second.json()["items"][0]["id"] != first.json()["items"][0]["id"]
    assert client.get(path, params={"q": "alice@example.com"}).json()["total"] == 1
    filtered = client.get(path, params={"q": "walking", "status": "PENDING"}).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["content"] == "Walking reminder"
    assert client.get(path, params={"q": "%"}).json()["total"] == 1
    assert client.get(path, params={"q": "_"}).json()["total"] == 0
    assert client.get(path, params={"q": "x" * 101}).status_code == 422


def test_reject_empty_feedback_update(admin_client):
    client, principal, _engine = admin_client
    principal["id"] = "admin"
    assert client.patch("/api/v1/admin/feedback/1", json={}).status_code == 400
    assert client.patch("/api/v1/admin/feedback/1", json={"status": "INVALID"}).status_code == 422


def test_admin_identity_rejects_query_token():
    app = FastAPI()
    app.include_router(router, prefix="/api/v1")
    with TestClient(app) as client:
        response = client.get("/api/v1/admin/me?x_token_query=secret")
    assert response.status_code == 401


def test_overview_counts_only_live_published_knowledge(admin_client):
    client, principal, engine = admin_client
    principal["id"] = "admin"
    with Session(engine) as db:
        db.add_all([
            RagDocumentEntity(id="live", title="Live", language="en", publisher="Clinic",
                              current_version_id="version_live", created_by="admin"),
            RagDocumentEntity(id="archived", title="Old", language="en", publisher="Clinic",
                              current_version_id="version_old", created_by="admin",
                              archived_at=datetime.datetime.now()),
        ])
        db.add_all([
            RagDocumentVersionEntity(id="version_live", document_id="live", version_number=1,
                                     markdown_content="live", content_sha256="x", status="PUBLISHED",
                                     created_by="admin"),
            RagDocumentVersionEntity(id="version_old", document_id="archived", version_number=1,
                                     markdown_content="old", content_sha256="y", status="PUBLISHED",
                                     created_by="admin"),
        ])
        db.add_all([
            RagChunkEntity(id="chunk_live", version_id="version_live", position=0,
                           content="live", content_sha256="x", excluded=False),
            RagChunkEntity(id="chunk_excluded", version_id="version_live", position=1,
                           content="excluded", content_sha256="y", excluded=True),
            RagChunkEntity(id="chunk_old", version_id="version_old", position=0,
                           content="old", content_sha256="z", excluded=False),
            RagIngestionJobEntity(id="job_failed", version_id="version_live",
                                  requested_by="admin", status="FAILED"),
            RagRetrievalMetricEntity(id="recent_hit", duration_ms=10, result_count=1, mode="HYBRID"),
            RagRetrievalMetricEntity(id="recent_miss", duration_ms=30, result_count=0, mode="NO_MATCH"),
            RagRetrievalMetricEntity(id="recent_error", duration_ms=100, result_count=0,
                                     mode="ERROR", error_code="RuntimeError"),
            RagRetrievalMetricEntity(id="old_miss", duration_ms=200, result_count=0,
                                     mode="NO_MATCH",
                                     created_at=datetime.datetime.now() - datetime.timedelta(days=8)),
        ])
        db.commit()
    result = client.get("/api/v1/admin/overview")
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["knowledge_versions_by_status"]["PUBLISHED"] == 1
    assert data["published_chunk_count"] == 1
    assert data["failed_index_job_count"] == 1
    assert data["retrieval_count_7d"] == 2
    assert data["no_hit_rate_7d"] == 0.5
    assert data["retrieval_p95_ms_7d"] == 30


def test_additive_migration_preserves_existing_records(monkeypatch):
    from scripts import migrate_admin_foundation

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE account (id VARCHAR(80) PRIMARY KEY, status VARCHAR(50))"))
        connection.execute(text("INSERT INTO account (id, status) VALUES ('existing', 'ACTIVE')"))
        connection.execute(text("CREATE TABLE sys_feedback (id INTEGER PRIMARY KEY, content TEXT)"))
        connection.execute(text("INSERT INTO sys_feedback (id, content) VALUES (1, 'original')"))
    monkeypatch.setattr(migrate_admin_foundation, "engine", engine)
    migrate_admin_foundation.migrate()
    migrate_admin_foundation.migrate()
    with engine.connect() as connection:
        assert connection.execute(text("SELECT access_role FROM account WHERE id='existing'")).scalar() == "USER"
        assert connection.execute(text("SELECT status, content FROM sys_feedback WHERE id=1")).one() == ("PENDING", "original")
        assert inspect(connection).has_table("admin_audit_log")
        assert connection.execute(text("SELECT admin_token_version FROM account WHERE id='existing'")).scalar() == 0
    engine.dispose()


def test_admin_account_lifecycle_is_audited(admin_client):
    client, principal, engine = admin_client
    principal["id"] = "admin"
    created = client.post("/api/v1/admin/admins", json={
        "username": "second", "password": "long-secret-123"
    })
    assert created.status_code == 201, created.text
    admin_id = created.json()["id"]
    assert len(client.get("/api/v1/admin/admins").json()["items"]) == 3
    assert client.patch("/api/v1/admin/admins/admin/status").status_code == 409
    assert client.post(f"/api/v1/admin/admins/{admin_id}/reset-password", json={
        "password": "replacement-123"
    }).status_code == 200
    assert client.patch(f"/api/v1/admin/admins/{admin_id}/status").status_code == 200
    assert client.get("/api/v1/admin/audit").json()["total"] == 3
    with Session(engine) as db:
        second = db.get(AccountEntity, admin_id)
        assert second.admin_disabled_at is not None
        assert second.password != "replacement-123"


def test_admin_login_rejects_user_and_disabled_account(admin_client):
    from app.api.admin_routes import password_context

    client, principal, engine = admin_client
    with Session(engine) as db:
        for account_id in ("admin", "user", "disabled"):
            db.get(AccountEntity, account_id).password = password_context.hash("long-secret-123")
        db.commit()
    for username in ("user", "disabled"):
        assert client.post("/api/v1/admin/login", json={
            "username": username, "password": "long-secret-123"
        }).status_code == 401
    result = client.post("/api/v1/admin/login", json={
        "username": "admin", "password": "long-secret-123"
    })
    assert result.status_code == 200, result.text
    assert result.json()["token"]
    assert "password" not in result.json()["admin"]
    principal["id"] = "admin"
    assert client.get("/api/v1/admin/audit").json()["items"][0]["action"] == "admin.login"


def test_password_reset_revokes_existing_admin_token(admin_client):
    from app.api.admin_routes import password_context

    client, _principal, engine = admin_client
    with Session(engine) as db:
        db.get(AccountEntity, "admin").password = password_context.hash("long-secret-123")
        db.commit()
    client.app.dependency_overrides.pop(get_admin_identity)
    login = client.post("/api/v1/admin/login", json={
        "username": "admin", "password": "long-secret-123"
    })
    assert login.status_code == 200, login.text
    old_header = {"X-Token": login.json()["token"]}
    assert client.get("/api/v1/admin/me", headers=old_header).status_code == 200
    reset = client.post("/api/v1/admin/admins/admin/reset-password", headers=old_header,
                        json={"password": "replacement-123"})
    assert reset.status_code == 200, reset.text
    assert client.get("/api/v1/admin/me", headers=old_header).status_code == 401
    assert client.post("/api/v1/admin/login", json={
        "username": "admin", "password": "long-secret-123"
    }).status_code == 401
    new_login = client.post("/api/v1/admin/login", json={
        "username": "admin", "password": "replacement-123"
    })
    assert new_login.status_code == 200
    assert client.get("/api/v1/admin/me", headers={"X-Token": new_login.json()["token"]}).status_code == 200
