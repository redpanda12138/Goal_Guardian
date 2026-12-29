"""Publication changes the live pointer only after independent review and staging."""

from sqlalchemy.orm import Session
from sqlalchemy import create_engine

from tests.test_admin_rag_drafts import rag_client
from app.db.rag_entities import RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity
from app.db.sys_entities import AdminAuditEntity
from app.api import admin_rag_routes
from app.services.mas.published_knowledge_retrieval import retrieve_published


def test_staged_preview_is_admin_only_and_never_publishes(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag"
    probe = {"query": "walking"}
    assert client.post(path + "/versions/unknown/preview", json=probe).status_code == 403
    principal["id"] = "author"
    created = client.post(path + "/documents", json={
        "title": "Guide", "language": "en", "publisher": "Clinic",
        "markdown_content": "# Route\n\nWalking outdoors.\n\n# Hidden\n\nWalking indoors."}).json()
    vid = created["version"]["id"]
    version = path + "/versions/" + vid
    preview = version + "/preview"
    assert client.post(preview, json=probe).status_code == 409
    first, second = client.get(version + "/chunks").json()["items"]
    assert client.patch(path + "/chunks/" + second["id"], json={"excluded": True}).status_code == 200
    principal["id"] = "reviewer"
    assert client.post(version + "/approve", json={}).status_code == 200
    with Session(engine) as db:
        db.get(RagDocumentVersionEntity, vid).status = "STAGED"
        db.commit()
    assert client.post(preview, json={"query": " "}).status_code == 422
    items = client.post(preview, json=probe).json()["items"]
    assert [item["source_id"] for item in items] == [first["id"]]
    assert client.post(path + "/retrieve-test", json=probe).json()["items"] == []
    assert client.post(path + "/documents/" + created["document"]["id"] + "/archive").status_code == 200
    assert client.post(preview, json=probe).status_code == 409


def test_publication_switches_live_version_atomically(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag"
    principal["id"] = "author"
    payload = {"title": "Walking guide", "language": "en", "publisher": "Clinic",
               "markdown_content": "# Walking\n\nStart slowly."}
    created = client.post(path + "/documents", json=payload).json()
    document_id = created["document"]["id"]
    first_id = created["version"]["id"]
    assert client.post(path + "/versions/" + first_id + "/publish").status_code == 409

    principal["id"] = "reviewer"
    assert client.post(path + "/versions/" + first_id + "/approve", json={}).status_code == 200
    assert client.post(path + "/versions/" + first_id + "/publish").status_code == 409
    with Session(engine) as db:
        db.get(RagDocumentVersionEntity, first_id).status = "STAGED"  # completed worker output
        db.commit()
    published = client.post(path + "/versions/" + first_id + "/publish")
    assert published.status_code == 200, published.text
    assert published.json()["document"]["current_version_id"] == first_id
    assert client.post(path + "/versions/" + first_id + "/publish").status_code == 409

    principal["id"] = "author"
    second = client.post(path + "/documents/" + document_id + "/versions", json={
        "markdown_content": "# Walking\n\nUpdated advice."})
    assert second.status_code == 201
    second_id = second.json()["id"]
    principal["id"] = "reviewer"
    assert client.post(path + "/versions/" + second_id + "/approve", json={}).status_code == 200
    with Session(engine) as db:
        db.get(RagDocumentVersionEntity, second_id).status = "STAGED"
        db.commit()
    assert client.post(path + "/versions/" + second_id + "/publish").status_code == 200
    with Session(engine) as db:
        assert db.get(RagDocumentEntity, document_id).current_version_id == second_id
        assert db.get(RagDocumentVersionEntity, first_id).status == "SUPERSEDED"
        assert db.get(RagDocumentVersionEntity, second_id).status == "PUBLISHED"
        assert db.query(AdminAuditEntity).filter_by(action="rag.version.publish").count() == 2


def test_admin_retrieval_probe_is_private_and_uses_published_content(rag_client, monkeypatch):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag"
    assert client.post(path + "/retrieve-test", json={"query": "walking"}).status_code == 403
    principal["id"] = "author"
    created = client.post(path + "/documents", json={
        "title": "Walking guide", "language": "en", "publisher": "Clinic",
        "markdown_content": "# Walking\n\nWalking slowly helps."}).json()
    version_id = created["version"]["id"]
    principal["id"] = "reviewer"
    assert client.post(path + "/versions/" + version_id + "/approve", json={}).status_code == 200
    with Session(engine) as db:
        db.get(RagDocumentVersionEntity, version_id).status = "STAGED"
        db.commit()
    assert client.post(path + "/versions/" + version_id + "/publish").status_code == 200

    def lexical_only(db, query, *, top_k):
        def unavailable():
            raise RuntimeError("embedding unavailable")
        return retrieve_published(db, query, top_k=top_k, provider_factory=unavailable)

    monkeypatch.setattr(admin_rag_routes, "retrieve_published", lexical_only)
    response = client.post(path + "/retrieve-test", json={"query": "walking"})
    assert response.status_code == 200, response.text
    assert len(response.json()["items"]) == 1
    assert response.json()["items"][0]["content"] == "Walking slowly helps."
    assert client.post(path + "/retrieve-test", json={"query": "walking", "top_k": 6}).status_code == 422


def test_archived_document_immediately_leaves_retrieval_and_remains_auditable(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag"
    principal["id"] = "author"
    created = client.post(path + "/documents", json={
        "title": "Walking guide", "language": "en", "publisher": "Clinic",
        "markdown_content": "# Walking\n\nWalking slowly helps.",
    }).json()
    document_id = created["document"]["id"]
    version_id = created["version"]["id"]
    principal["id"] = "reviewer"
    assert client.post(path + "/versions/" + version_id + "/approve", json={}).status_code == 200
    with Session(engine) as db:
        db.get(RagDocumentVersionEntity, version_id).status = "STAGED"
        db.commit()
    assert client.post(path + "/versions/" + version_id + "/publish").status_code == 200

    assert client.post(path + "/documents/" + document_id + "/archive").status_code == 200
    assert client.post(path + "/documents/" + document_id + "/archive").status_code == 409
    assert client.post(path + "/versions/" + version_id + "/publish").status_code == 409
    assert client.post(path + "/documents/" + document_id + "/versions", json={
        "markdown_content": "# Walking\n\nNew content.",
    }).status_code == 409
    assert client.get(path + "/documents").json()["total"] == 0
    archived = client.get(path + "/documents?archived=true").json()
    assert archived["total"] == 1
    assert archived["items"][0]["id"] == document_id
    detail = client.get(path + "/documents/" + document_id).json()["document"]
    assert detail["archived_at"] is not None
    with Session(engine) as db:
        def unavailable():
            raise RuntimeError("embedding unavailable")
        assert retrieve_published(db, "walking", provider_factory=unavailable) == []
        assert db.get(RagDocumentVersionEntity, version_id).status == "PUBLISHED"
        assert db.query(AdminAuditEntity).filter_by(action="rag.document.archive").count() == 1


def test_archived_draft_cannot_be_edited_or_approved(rag_client):
    client, principal, _engine = rag_client
    path = "/api/v1/admin/rag"
    principal["id"] = "author"
    created = client.post(path + "/documents", json={
        "title": "Walking guide", "language": "en", "publisher": "Clinic",
        "markdown_content": "# Walking\n\nWalking slowly helps.",
    }).json()
    document_id = created["document"]["id"]
    version_id = created["version"]["id"]
    chunk_id = client.get(path + "/versions/" + version_id + "/chunks").json()["items"][0]["id"]
    assert client.post(path + "/documents/" + document_id + "/archive").status_code == 200
    assert client.patch(path + "/chunks/" + chunk_id, json={"excluded": True}).status_code == 409
    principal["id"] = "reviewer"
    assert client.post(path + "/versions/" + version_id + "/approve", json={}).status_code == 409


def test_index_job_history_is_private_filterable_and_paginated(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag"
    assert client.get(path + "/jobs").status_code == 403
    principal["id"] = "author"
    version_ids = []
    for title in ("Walking", "Running"):
        created = client.post(path + "/documents", json={
            "title": title, "language": "en", "publisher": "Clinic",
            "markdown_content": f"# {title}\n\nReview progress weekly.",
        }).json()
        version_ids.append(created["version"]["id"])
    with Session(engine) as db:
        db.add_all([
            RagIngestionJobEntity(id="job_1", version_id=version_ids[0], requested_by="author", status="FAILED"),
            RagIngestionJobEntity(id="job_2", version_id=version_ids[1], requested_by="author", status="SUCCEEDED"),
        ])
        db.commit()
    response = client.get(path + "/jobs?page=1&page_size=1")
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert len(response.json()["items"]) == 1
    filtered = client.get(path + "/jobs?status=FAILED").json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["id"] == "job_1"
    assert client.get(path + "/jobs?status=unknown").status_code == 422


def test_rag_settings_are_private_validated_persisted_and_audited(rag_client):
    client, principal, engine = rag_client
    path = "/api/v1/admin/rag/settings"
    assert client.get(path).status_code == 403
    principal["id"] = "author"
    defaults = client.get(path).json()
    assert defaults["rrf_constant"] == 60
    updated = dict(defaults, lexical_weight=0.7, vector_weight=0.3,
                   minimum_similarity=0.4, lexical_candidates=10)
    assert client.patch(path, json=updated).status_code == 200
    assert client.get(path).json() == updated
    assert client.patch(path, json=dict(updated, vector_weight=0.5)).status_code == 422
    assert client.patch(path, json=dict(updated, minimum_similarity=1.1)).status_code == 422
    assert client.patch(path, json=dict(updated, lexical_candidates=21)).status_code == 422
    assert client.post(path + "/reset").json() == defaults
    with Session(engine) as db:
        assert db.query(AdminAuditEntity).filter_by(action="rag.settings.update").count() == 2


def test_rag_migration_seeds_settings_without_overwriting_changes(monkeypatch):
    from scripts import migrate_rag_documents
    engine = create_engine("sqlite:///:memory:")
    monkeypatch.setattr(migrate_rag_documents, "engine", engine)
    migrate_rag_documents.migrate()
    with engine.begin() as connection:
        assert connection.exec_driver_sql("SELECT lexical_weight FROM rag_runtime_config WHERE id=1").scalar() == 0.5
        connection.exec_driver_sql("UPDATE rag_runtime_config SET lexical_weight=0.7 WHERE id=1")
    migrate_rag_documents.migrate()
    with engine.connect() as connection:
        assert connection.exec_driver_sql("SELECT lexical_weight FROM rag_runtime_config WHERE id=1").scalar() == 0.7
    engine.dispose()
