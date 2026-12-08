"""Publication changes the live pointer only after independent review and staging."""

from sqlalchemy.orm import Session

from tests.test_admin_rag_drafts import rag_client
from app.db.rag_entities import RagDocumentEntity, RagDocumentVersionEntity
from app.db.sys_entities import AdminAuditEntity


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
