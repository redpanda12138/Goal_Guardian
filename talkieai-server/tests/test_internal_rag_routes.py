"""Service-only retrieval requires a configured shared secret."""

import os

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("SQL_ECHO", "false")
os.environ.setdefault("TOKEN_SECRET", "test-secret")
os.environ.setdefault("TOKEN_EXPIRE_TIME", "3600")

from app.api import internal_rag_routes  # noqa: E402
from app.db import Base, get_db  # noqa: E402
from app.db.rag_entities import RagRetrievalMetricEntity  # noqa: E402


def test_internal_retrieval_requires_configured_secret(monkeypatch):
    app = FastAPI()
    app.include_router(internal_rag_routes.router, prefix="/api/v1")
    app.dependency_overrides[get_db] = lambda: None
    monkeypatch.setattr(internal_rag_routes, "retrieve_published",
                        lambda db, query, *, top_k: [{"source_id": "published123", "content": query}])
    path = "/api/v1/internal/rag/retrieve"
    with TestClient(app) as client:
        monkeypatch.delenv("RAG_SERVICE_TOKEN", raising=False)
        assert client.post(path, json={"query": "walking"}).status_code == 503
        monkeypatch.setenv("RAG_SERVICE_TOKEN", "a" * 32)
        assert client.post(path, json={"query": "walking"}).status_code == 403
        assert client.post(path, headers={"X-Rag-Service-Token": "wrong"},
                           json={"query": "walking"}).status_code == 403
        accepted = client.post(path, headers={"X-Rag-Service-Token": "a" * 32},
                               json={"query": "walking"})
        assert accepted.status_code == 200 and accepted.json()["items"][0]["content"] == "walking"
        assert client.post(path, headers={"X-Rag-Service-Token": "a" * 32},
                           json={"query": "walking", "top_k": 9}).status_code == 422


def test_internal_retrieval_records_anonymous_metrics_without_query(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    app = FastAPI()
    app.include_router(internal_rag_routes.router, prefix="/api/v1")

    def session_override():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = session_override
    monkeypatch.setenv("RAG_SERVICE_TOKEN", "a" * 32)
    monkeypatch.setattr(internal_rag_routes, "retrieve_published", lambda *_args, **_kwargs: [])
    with TestClient(app) as client:
        response = client.post("/api/v1/internal/rag/retrieve",
                               headers={"X-Rag-Service-Token": "a" * 32},
                               json={"query": "private walking question"})
        assert response.status_code == 200, response.text
    with Session(engine) as db:
        metric = db.query(RagRetrievalMetricEntity).one()
        assert metric.mode == "NO_MATCH" and metric.result_count == 0
        assert metric.duration_ms >= 0 and metric.error_code is None
        assert "private walking question" not in str(metric.__dict__)
    engine.dispose()
