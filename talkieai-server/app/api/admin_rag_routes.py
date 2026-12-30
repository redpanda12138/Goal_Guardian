"""Administrator-only draft knowledge ingestion and independent review."""

import datetime
import hashlib
import math
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import AnyHttpUrl, BaseModel, ValidationError, constr, parse_obj_as, validator
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.admin_auth import require_admin
from app.db import get_db
from app.db.account_entities import AccountEntity
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity, RagRuntimeConfigEntity
from app.db.sys_entities import AdminAuditEntity
from app.db.rag_entities import RagRebuildEntity
from app.services.mas.markdown_chunks import split_markdown
from mas.common.lexical_retriever import LexicalRetriever
from app.services.mas.published_knowledge_retrieval import DEFAULT_SETTINGS, retrieve_published


router = APIRouter(prefix="/admin/rag", tags=["admin-rag"])
MAX_MARKDOWN_BYTES = 2_000_000
MARKDOWN_MEDIA_TYPES = {"text/markdown", "text/plain", "application/octet-stream"}


def _limit_markdown_bytes(value: str) -> str:
    if len(value.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise ValueError("Markdown content exceeds 2 MB")
    return value


async def _read_markdown_file(file: UploadFile) -> str:
    if not file.filename or not file.filename.lower().endswith(".md"):
        raise HTTPException(status_code=422, detail="Only .md files are supported")
    media_type = (file.content_type or "").split(";", 1)[0].strip().lower()
    if media_type and media_type not in MARKDOWN_MEDIA_TYPES:
        raise HTTPException(status_code=415, detail="Unsupported Markdown media type")
    raw = await file.read(MAX_MARKDOWN_BYTES + 1)
    if len(raw) > MAX_MARKDOWN_BYTES:
        raise HTTPException(status_code=413, detail="Markdown content exceeds 2 MB")
    try:
        markdown = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="Markdown must be valid UTF-8") from exc
    if "\x00" in markdown:
        raise HTTPException(status_code=422, detail="Markdown must be plain text")
    return markdown


class KnowledgeInput(BaseModel):
    @validator("*")
    def reject_null_bytes(cls, value):
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Text must not contain null bytes")
        return value


class NewDocument(KnowledgeInput):
    title: constr(min_length=1, max_length=250)
    language: constr(regex="^(en|zh)$")
    publisher: constr(min_length=1, max_length=250)
    source_url: Optional[constr(max_length=1000)] = None
    markdown_content: constr(min_length=1, max_length=MAX_MARKDOWN_BYTES)
    _check_markdown_size = validator("markdown_content", allow_reuse=True)(_limit_markdown_bytes)

    @validator("source_url")
    def _check_source_url(cls, value):
        if value is None:
            return None
        if value != value.strip() or any(ord(char) < 32 for char in value):
            raise ValueError("Source URL must be an HTTP(S) URL")
        try:
            parsed = parse_obj_as(AnyHttpUrl, value)
        except ValidationError as exc:
            raise ValueError("Source URL must be a valid HTTP(S) URL") from exc
        if parsed.user or parsed.password:
            raise ValueError("Source URL must be an HTTP(S) URL without credentials")
        return value


class NewVersion(KnowledgeInput):
    markdown_content: constr(min_length=1, max_length=MAX_MARKDOWN_BYTES)
    _check_markdown_size = validator("markdown_content", allow_reuse=True)(_limit_markdown_bytes)


class ChunkUpdate(KnowledgeInput):
    content: Optional[constr(min_length=1, max_length=1000)] = None
    excluded: Optional[bool] = None


class Approval(KnowledgeInput):
    note: Optional[constr(max_length=2000)] = None


class RetrievalTest(KnowledgeInput):
    query: constr(min_length=1, max_length=1000)
    top_k: int = 3


class RuntimeSettings(BaseModel):
    lexical_candidates: int
    vector_candidates: int
    lexical_weight: float
    vector_weight: float
    minimum_similarity: float
    rrf_constant: int


def _settings(row: Optional[RagRuntimeConfigEntity]) -> dict:
    return {key: getattr(row, key) if row is not None else value
            for key, value in DEFAULT_SETTINGS.items()}


def _validate_settings(values: dict) -> None:
    if (not 1 <= values["lexical_candidates"] <= 20 or
            not 1 <= values["vector_candidates"] <= 20 or
            not 1 <= values["rrf_constant"] <= 1000):
        raise HTTPException(status_code=422, detail="Candidate limits or RRF constant are invalid")
    weights = (values["lexical_weight"], values["vector_weight"])
    if (any(not math.isfinite(weight) or weight < 0 or weight > 1 for weight in weights)
            or not math.isclose(sum(weights), 1.0, abs_tol=1e-9)
            or not math.isfinite(values["minimum_similarity"])
            or not 0 <= values["minimum_similarity"] <= 1):
        raise HTTPException(status_code=422, detail="Weights or similarity threshold are invalid")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _document(row: RagDocumentEntity) -> dict:
    return {
        "id": row.id, "title": row.title, "language": row.language,
        "publisher": row.publisher, "source_url": row.source_url,
        "current_version_id": row.current_version_id,
        "archived_at": row.archived_at, "created_by": row.created_by,
        "created_at": row.created_at,
    }


def _version(row: RagDocumentVersionEntity) -> dict:
    return {
        "id": row.id, "document_id": row.document_id,
        "version_number": row.version_number, "status": row.status,
        "content_sha256": row.content_sha256, "markdown_content": row.markdown_content,
        "created_by": row.created_by, "created_at": row.created_at,
        "reviewed_by": row.reviewed_by, "reviewed_at": row.reviewed_at,
        "review_note": row.review_note,
    }


def _chunk(row: RagChunkEntity) -> dict:
    return {
        "id": row.id, "version_id": row.version_id, "position": row.position,
        "heading_path": row.heading_path, "content": row.content,
        "content_sha256": row.content_sha256, "excluded": row.excluded,
    }


def _job(row: RagIngestionJobEntity) -> dict:
    return {
        "id": row.id, "version_id": row.version_id, "status": row.status,
        "attempts": row.attempts, "error_code": row.error_code,
        "created_at": row.created_at, "started_at": row.started_at,
        "finished_at": row.finished_at,
    }


def _add_version(db: Session, document_id: str, number: int, markdown: str, actor_id: str) -> RagDocumentVersionEntity:
    try:
        parts = split_markdown(markdown)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    version = RagDocumentVersionEntity(
        id=f"version_{uuid.uuid4().hex}", document_id=document_id,
        version_number=number, markdown_content=markdown,
        content_sha256=_hash(markdown), status="DRAFT", created_by=actor_id,
    )
    db.add(version)
    # Scalar foreign keys alone do not order ORM inserts across these mappers.
    db.flush()
    for position, (heading, content) in enumerate(parts):
        db.add(RagChunkEntity(
            id=f"chunk_{uuid.uuid4().hex}", version_id=version.id,
            position=position, heading_path=heading[:1000], content=content,
            content_sha256=_hash(content), excluded=False,
        ))
    return version


@router.get("/documents")
def list_documents(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    archived: bool = Query(False),
    db: Session = Depends(get_db), _admin: AccountEntity = Depends(require_admin),
):
    archived_filter = (RagDocumentEntity.archived_at.is_not(None) if archived
                       else RagDocumentEntity.archived_at.is_(None))
    query = db.query(RagDocumentEntity).filter(archived_filter)
    rows = (query.order_by(RagDocumentEntity.created_at.desc(), RagDocumentEntity.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {"total": query.count(), "items": [_document(row) for row in rows]}


@router.post("/documents", status_code=201)
def create_document(
    request: NewDocument, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    if not request.title.strip() or not request.publisher.strip():
        raise HTTPException(status_code=422, detail="Title and publisher are required")
    document = RagDocumentEntity(
        id=f"document_{uuid.uuid4().hex}", title=request.title.strip(),
        language=request.language, publisher=request.publisher.strip(),
        source_url=request.source_url, created_by=admin.id,
    )
    db.add(document)
    db.flush()
    version = _add_version(db, document.id, 1, request.markdown_content, admin.id)
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.document.create", resource_type="rag_document",
        resource_id=document.id, outcome="SUCCESS", change_summary=version.id,
    ))
    db.commit()
    return {"document": _document(document), "version": _version(version)}


@router.post("/uploads/documents", status_code=201)
async def upload_document(
    title: str = Form(...), language: str = Form(...), publisher: str = Form(...),
    source_url: Optional[str] = Form(None), file: UploadFile = File(...),
    db: Session = Depends(get_db), admin: AccountEntity = Depends(require_admin),
):
    markdown = await _read_markdown_file(file)
    try:
        request = NewDocument(
            title=title, language=language, publisher=publisher,
            source_url=source_url, markdown_content=markdown,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid document metadata or Markdown") from exc
    return create_document(request, db, admin)


@router.get("/documents/{document_id}")
def get_document(
    document_id: str, db: Session = Depends(get_db),
    _admin: AccountEntity = Depends(require_admin),
):
    document = db.get(RagDocumentEntity, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    versions = (db.query(RagDocumentVersionEntity).filter_by(document_id=document_id)
                .order_by(RagDocumentVersionEntity.version_number.desc()).all())
    return {"document": _document(document), "versions": [_version(row) for row in versions]}


@router.post("/documents/{document_id}/archive")
def archive_document(
    document_id: str, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    document = db.query(RagDocumentEntity).filter_by(id=document_id).with_for_update().first()
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.archived_at is not None:
        raise HTTPException(status_code=409, detail="Document is already archived")
    document.archived_at = datetime.datetime.now()
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.document.archive", resource_type="rag_document",
        resource_id=document.id, outcome="SUCCESS",
        change_summary=f"current_version={document.current_version_id or 'none'}",
    ))
    db.commit()
    return _document(document)


@router.post("/documents/{document_id}/versions", status_code=201)
def create_version(
    document_id: str, request: NewVersion, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    document = db.query(RagDocumentEntity).filter_by(id=document_id).with_for_update().first()
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.archived_at is not None:
        raise HTTPException(status_code=409, detail="Document is archived")
    duplicate = (db.query(RagDocumentVersionEntity.version_number)
                 .filter_by(document_id=document_id, content_sha256=_hash(request.markdown_content))
                 .first())
    if duplicate is not None:
        raise HTTPException(status_code=409, detail=f"Markdown already exists as version {duplicate[0]}")
    previous = db.query(func.max(RagDocumentVersionEntity.version_number)).filter_by(document_id=document_id).scalar() or 0
    version = _add_version(db, document_id, previous + 1, request.markdown_content, admin.id)
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.version.create", resource_type="rag_version",
        resource_id=version.id, outcome="SUCCESS", change_summary=f"version {previous + 1}",
    ))
    db.commit()
    return _version(version)


@router.post("/uploads/documents/{document_id}/versions", status_code=201)
async def upload_version(
    document_id: str, file: UploadFile = File(...),
    db: Session = Depends(get_db), admin: AccountEntity = Depends(require_admin),
):
    markdown = await _read_markdown_file(file)
    try:
        request = NewVersion(markdown_content=markdown)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail="Invalid Markdown") from exc
    return create_version(document_id, request, db, admin)


@router.get("/versions/{version_id}/chunks")
def list_chunks(
    version_id: str, db: Session = Depends(get_db),
    _admin: AccountEntity = Depends(require_admin),
):
    version = db.get(RagDocumentVersionEntity, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    chunks = (db.query(RagChunkEntity).filter_by(version_id=version_id)
              .order_by(RagChunkEntity.position).all())
    return {"version": _version(version), "items": [_chunk(row) for row in chunks]}


@router.patch("/chunks/{chunk_id}")
def update_chunk(
    chunk_id: str, request: ChunkUpdate, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    if not request.__fields_set__:
        raise HTTPException(status_code=400, detail="No changes supplied")
    chunk = db.query(RagChunkEntity).filter_by(id=chunk_id).with_for_update().first()
    if chunk is None:
        raise HTTPException(status_code=404, detail="Chunk not found")
    version = db.query(RagDocumentVersionEntity).filter_by(id=chunk.version_id).with_for_update().first()
    document = db.get(RagDocumentEntity, version.document_id)
    if document.archived_at is not None:
        raise HTTPException(status_code=409, detail="Document is archived")
    if version.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Approved chunks are immutable")
    if "content" in request.__fields_set__:
        if request.content is None or not request.content.strip():
            raise HTTPException(status_code=422, detail="Chunk content is empty")
        chunk.content = request.content.strip()
        chunk.content_sha256 = _hash(chunk.content)
    if "excluded" in request.__fields_set__:
        if request.excluded is None:
            raise HTTPException(status_code=422, detail="Excluded must be a boolean")
        chunk.excluded = request.excluded
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.chunk.update", resource_type="rag_chunk",
        resource_id=chunk.id, outcome="SUCCESS",
        change_summary=",".join(sorted(request.__fields_set__)),
    ))
    db.commit()
    return _chunk(chunk)


@router.post("/versions/{version_id}/approve")
def approve_version(
    version_id: str, request: Approval, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    version = db.query(RagDocumentVersionEntity).filter_by(id=version_id).with_for_update().first()
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    document = db.get(RagDocumentEntity, version.document_id)
    if document.archived_at is not None:
        raise HTTPException(status_code=409, detail="Document is archived")
    if version.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft versions can be approved")
    if version.created_by == admin.id:
        raise HTTPException(status_code=409, detail="A different administrator must review this version")
    included = db.query(RagChunkEntity.id).filter_by(version_id=version_id, excluded=False).first()
    if included is None:
        raise HTTPException(status_code=409, detail="No included chunks to approve")
    version.status = "APPROVED"
    version.reviewed_by = admin.id
    version.reviewed_at = datetime.datetime.now()
    version.review_note = request.note
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.version.approve", resource_type="rag_version",
        resource_id=version.id, outcome="SUCCESS", change_summary="approved",
    ))
    db.commit()
    return _version(version)


@router.post("/versions/{version_id}/index", status_code=202)
def enqueue_index(
    version_id: str, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    if db.bind is None or db.bind.dialect.name != "postgresql":
        raise HTTPException(status_code=503, detail="Vector indexing requires PostgreSQL")
    version = db.query(RagDocumentVersionEntity).filter_by(id=version_id).with_for_update().first()
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    document = db.get(RagDocumentEntity, version.document_id)
    if document.archived_at is not None:
        raise HTTPException(status_code=409, detail="Document is archived")
    if version.status not in ("APPROVED", "INDEXING_FAILED"):
        raise HTTPException(status_code=409, detail="Version is not ready for indexing")
    pending = db.query(RagIngestionJobEntity.id).filter(
        RagIngestionJobEntity.version_id == version_id,
        RagIngestionJobEntity.status.in_(("QUEUED", "RUNNING")),
    ).first()
    if pending:
        raise HTTPException(status_code=409, detail="Indexing is already queued")
    job = RagIngestionJobEntity(
        id=f"job_{uuid.uuid4().hex}", version_id=version_id,
        requested_by=admin.id, status="QUEUED",
    )
    db.add(job)
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.version.index", resource_type="rag_version",
        resource_id=version_id, outcome="SUCCESS", change_summary=job.id,
    ))
    db.commit()
    return _job(job)


@router.get("/jobs/{job_id}")
def get_index_job(
    job_id: str, db: Session = Depends(get_db),
    _admin: AccountEntity = Depends(require_admin),
):
    job = db.get(RagIngestionJobEntity, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Indexing job not found")
    return _job(job)


@router.get("/jobs")
def list_index_jobs(
    page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db), _admin: AccountEntity = Depends(require_admin),
):
    allowed = {"QUEUED", "RUNNING", "SUCCEEDED", "FAILED"}
    if status is not None and status not in allowed:
        raise HTTPException(status_code=422, detail="Invalid job status")
    query = db.query(RagIngestionJobEntity)
    if status is not None:
        query = query.filter(RagIngestionJobEntity.status == status)
    rows = (query.order_by(RagIngestionJobEntity.created_at.desc(), RagIngestionJobEntity.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {"total": query.count(), "items": [_job(row) for row in rows]}


@router.post("/versions/{version_id}/publish")
def publish_version(
    version_id: str, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    # Serialize every publication for one document on its parent row.
    candidate = db.get(RagDocumentVersionEntity, version_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Version not found")
    document = db.query(RagDocumentEntity).filter_by(id=candidate.document_id).with_for_update().first()
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if document.archived_at is not None:
        raise HTTPException(status_code=409, detail="Document is archived")
    version = (db.query(RagDocumentVersionEntity).filter_by(id=version_id)
               .with_for_update().populate_existing().first())
    if version.status != "STAGED" or version.reviewed_by is None:
        raise HTTPException(status_code=409, detail="Only reviewed and indexed versions can be published")
    previous_id = document.current_version_id
    if previous_id is not None:
        previous = db.query(RagDocumentVersionEntity).filter_by(id=previous_id).with_for_update().first()
        if previous is None or previous.document_id != document.id or previous.status != "PUBLISHED":
            raise HTTPException(status_code=409, detail="Current published version is inconsistent")
        previous.status = "SUPERSEDED"
    version.status = "PUBLISHED"
    document.current_version_id = version.id
    db.add(AdminAuditEntity(
        actor_id=admin.id, action="rag.version.publish", resource_type="rag_version",
        resource_id=version.id, outcome="SUCCESS", change_summary=f"replaced={previous_id or 'none'}",
    ))
    db.commit()
    return {"document": _document(document), "version": _version(version)}


@router.post("/versions/{version_id}/preview")
def preview_staged(
    version_id: str, request: RetrievalTest, db: Session = Depends(get_db),
    _admin: AccountEntity = Depends(require_admin),
):
    if not request.query.strip() or not 1 <= request.top_k <= 5:
        raise HTTPException(status_code=422, detail="Provide a query and top_k between 1 and 5")
    rows = (db.query(RagChunkEntity, RagDocumentEntity)
            .select_from(RagChunkEntity)
            .join(RagDocumentVersionEntity, RagChunkEntity.version_id == RagDocumentVersionEntity.id)
            .join(RagDocumentEntity, RagDocumentVersionEntity.document_id == RagDocumentEntity.id)
            .filter(RagDocumentVersionEntity.id == version_id,
                    RagDocumentVersionEntity.status == "STAGED",
                    RagDocumentVersionEntity.reviewed_by.is_not(None),
                    RagDocumentEntity.archived_at.is_(None),
                    RagChunkEntity.excluded.is_(False))
            .order_by(RagChunkEntity.position).all())
    if not rows:
        raise HTTPException(status_code=409, detail="No reviewed staged content available")
    corpus = [{"source_id": chunk.id, "content": chunk.content, "approved": True,
               "metadata": {"title": doc.title, "publisher": doc.publisher,
                            "version_id": version_id, "retrieval_mode": "staged-lexical"}}
              for chunk, doc in rows]
    return {"items": LexicalRetriever(corpus).search(request.query, top_k=request.top_k)}


@router.get("/rebuild")
def rebuild_status(db: Session = Depends(get_db), _admin: AccountEntity = Depends(require_admin)):
    job = db.query(RagRebuildEntity).order_by(RagRebuildEntity.created_at.desc()).first()
    if not job:
        return None
    return {"id": job.id, "status": job.status, "chunk_count": job.chunk_count,
            "error_code": job.error_code, "created_at": job.created_at, "finished_at": job.finished_at}


@router.post("/rebuild", status_code=202)
def queue_rebuild(db: Session = Depends(get_db), admin: AccountEntity = Depends(require_admin)):
    if db.bind.dialect.name != "postgresql":
        raise HTTPException(status_code=503, detail="Rebuild requires PostgreSQL")
    db.execute(text("SELECT pg_advisory_xact_lock(684198)"))
    if db.query(RagRebuildEntity).filter_by(status="QUEUED").first():
        raise HTTPException(status_code=409, detail="A rebuild is already pending")
    job = RagRebuildEntity(id=f"rebuild_{uuid.uuid4().hex}", requested_by=admin.id)
    db.add(job)
    db.add(AdminAuditEntity(actor_id=admin.id, action="rag.rebuild.queue",
                            resource_type="rag_rebuild", resource_id=job.id,
                            outcome="SUCCESS", change_summary="published chunks"))
    db.commit()
    return {"id": job.id}


@router.post("/retrieve-test")
def test_retrieval(
    request: RetrievalTest, db: Session = Depends(get_db),
    _admin: AccountEntity = Depends(require_admin),
):
    if not 1 <= request.top_k <= 5:
        raise HTTPException(status_code=422, detail="top_k must be between 1 and 5")
    try:
        items = retrieve_published(db, request.query, top_k=request.top_k)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"items": items}


@router.get("/settings")
def get_settings(
    db: Session = Depends(get_db), _admin: AccountEntity = Depends(require_admin),
):
    return _settings(db.get(RagRuntimeConfigEntity, 1))


@router.patch("/settings")
def update_settings(
    request: RuntimeSettings, db: Session = Depends(get_db),
    admin: AccountEntity = Depends(require_admin),
):
    values = request.dict()
    _validate_settings(values)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        # Lock the singleton key even before the first row exists.
        db.execute(text("SELECT pg_advisory_xact_lock(684197)"))
    row = db.query(RagRuntimeConfigEntity).filter_by(id=1).with_for_update().first()
    before = _settings(row)
    if row is None:
        row = RagRuntimeConfigEntity(id=1)
        db.add(row)
    for key, value in values.items():
        setattr(row, key, value)
    row.updated_at = datetime.datetime.now()
    if values != before:
        db.add(AdminAuditEntity(
            actor_id=admin.id, action="rag.settings.update", resource_type="rag_runtime_config",
            resource_id="1", outcome="SUCCESS",
            change_summary=",".join(key for key in values if values[key] != before[key]),
        ))
    db.commit()
    return _settings(row)


@router.post("/settings/reset")
def reset_settings(
    db: Session = Depends(get_db), admin: AccountEntity = Depends(require_admin),
):
    return update_settings(RuntimeSettings(**DEFAULT_SETTINGS), db, admin)
