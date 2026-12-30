"""Administrator operations; ordinary user records are never exposed here."""

import datetime
import math
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from passlib.context import CryptContext
import jwt
from pydantic import BaseModel, constr
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.admin_auth import require_admin
from app.core import auth
from app.db import get_db
from app.db.account_entities import AccountEntity
from app.db.rag_entities import RagChunkEntity, RagDocumentEntity, RagDocumentVersionEntity, RagIngestionJobEntity, RagRetrievalMetricEntity
from app.db.sys_entities import AdminAuditEntity, FeedbackEntity


router = APIRouter(prefix="/admin", tags=["admin"])
password_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AdminLogin(BaseModel):
    username: str
    password: str


class AdminCreate(BaseModel):
    username: constr(min_length=1, max_length=80)
    password: constr(min_length=12)


class PasswordReset(BaseModel):
    password: constr(min_length=12)


class FeedbackUpdate(BaseModel):
    status: Optional[constr(regex="^(PENDING|PROCESSING|RESOLVED)$")] = None
    admin_note: Optional[constr(max_length=2000)] = None


def _feedback(item: FeedbackEntity) -> dict:
    return {
        "id": item.id,
        "content": item.content,
        "contact": item.contact,
        "status": item.status,
        "admin_note": item.admin_note,
        "handled_by": item.handled_by,
        "handled_at": item.handled_at,
        "create_time": item.create_time,
        "update_time": item.update_time,
    }


def _admin(item: AccountEntity) -> dict:
    return {
        "id": item.id, "username": item.username, "status": item.status,
        "disabled_at": item.admin_disabled_at, "created_at": item.create_time,
    }


@router.post("/login")
def admin_login(credentials: AdminLogin, db: Session = Depends(get_db)):
    account = db.query(AccountEntity).filter_by(username=credentials.username).first()
    if (account is None or not account.password
            or not password_context.verify(credentials.password, account.password)
            or account.access_role != "ADMIN" or account.status != "ACTIVE"
            or account.admin_disabled_at is not None):
        raise HTTPException(status_code=401, detail="Invalid administrator credentials")
    db.add(AdminAuditEntity(
        actor_id=account.id, action="admin.login", resource_type="admin",
        resource_id=account.id, outcome="SUCCESS",
    ))
    db.commit()
    token = jwt.encode({
        "sub": account.id, "iat": int(time.time()), "name": account.username,
        "admin_version": account.admin_token_version,
    }, auth.token_secret, algorithm=auth.algorithm)
    return {"token": token, "admin": _admin(account)}


@router.get("/me")
def admin_me(account: AccountEntity = Depends(require_admin)):
    return {"id": account.id, "username": account.username, "role": "ADMIN"}


@router.get("/admins")
def list_admins(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _account: AccountEntity = Depends(require_admin),
):
    query = db.query(AccountEntity).filter(AccountEntity.access_role == "ADMIN")
    rows = (query.order_by(AccountEntity.create_time.desc(), AccountEntity.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {"total": query.count(), "items": [_admin(item) for item in rows]}


@router.post("/admins", status_code=201)
def create_admin(
    request: AdminCreate,
    db: Session = Depends(get_db),
    account: AccountEntity = Depends(require_admin),
):
    username = request.username.strip()
    if not username or db.query(AccountEntity.id).filter_by(username=username).first():
        raise HTTPException(status_code=409, detail="Username unavailable")
    item = AccountEntity(
        id=f"admin_{uuid.uuid4().hex}", username=username,
        password=password_context.hash(request.password),
        access_role="ADMIN", status="ACTIVE",
    )
    db.add(item)
    db.add(AdminAuditEntity(
        actor_id=account.id, action="admin.create", resource_type="admin",
        resource_id=item.id, outcome="SUCCESS", change_summary="created",
    ))
    db.commit()
    db.refresh(item)
    return _admin(item)


@router.patch("/admins/{admin_id}/status")
def disable_admin(
    admin_id: str,
    db: Session = Depends(get_db),
    account: AccountEntity = Depends(require_admin),
):
    if admin_id == account.id:
        raise HTTPException(status_code=409, detail="Cannot disable your own account")
    item = db.query(AccountEntity).filter_by(id=admin_id, access_role="ADMIN").with_for_update().first()
    if item is None:
        raise HTTPException(status_code=404, detail="Administrator not found")
    if item.admin_disabled_at is not None:
        return _admin(item)
    active = db.query(AccountEntity).filter(
        AccountEntity.access_role == "ADMIN",
        AccountEntity.status == "ACTIVE",
        AccountEntity.admin_disabled_at.is_(None),
    ).with_for_update().all()
    if len(active) <= 1:
        raise HTTPException(status_code=409, detail="Cannot disable the last active administrator")
    item.admin_disabled_at = datetime.datetime.now()
    db.add(AdminAuditEntity(
        actor_id=account.id, action="admin.disable", resource_type="admin",
        resource_id=item.id, outcome="SUCCESS", change_summary="disabled",
    ))
    db.commit()
    db.refresh(item)
    return _admin(item)


@router.post("/admins/{admin_id}/reset-password")
def reset_admin_password(
    admin_id: str,
    request: PasswordReset,
    db: Session = Depends(get_db),
    account: AccountEntity = Depends(require_admin),
):
    item = db.query(AccountEntity).filter_by(id=admin_id, access_role="ADMIN").with_for_update().first()
    if item is None:
        raise HTTPException(status_code=404, detail="Administrator not found")
    item.password = password_context.hash(request.password)
    item.admin_token_version += 1
    db.add(AdminAuditEntity(
        actor_id=account.id, action="admin.reset_password", resource_type="admin",
        resource_id=item.id, outcome="SUCCESS", change_summary="password reset",
    ))
    db.commit()
    return {"id": item.id, "password_reset": True}


@router.get("/overview")
def overview(
    db: Session = Depends(get_db),
    _account: AccountEntity = Depends(require_admin),
):
    since = datetime.datetime.now() - datetime.timedelta(days=7)
    feedback = dict(
        db.query(FeedbackEntity.status, func.count(FeedbackEntity.id))
        .group_by(FeedbackEntity.status)
        .all()
    )
    documents = dict(
        db.query(RagDocumentVersionEntity.status, func.count(RagDocumentVersionEntity.id))
        .join(RagDocumentEntity, RagDocumentVersionEntity.document_id == RagDocumentEntity.id)
        .filter(RagDocumentEntity.archived_at.is_(None))
        .group_by(RagDocumentVersionEntity.status).all()
    )
    published_chunks = (db.query(func.count(RagChunkEntity.id))
        .join(RagDocumentVersionEntity, RagChunkEntity.version_id == RagDocumentVersionEntity.id)
        .join(RagDocumentEntity, RagDocumentVersionEntity.document_id == RagDocumentEntity.id)
        .filter(RagDocumentVersionEntity.status == "PUBLISHED",
                RagDocumentEntity.current_version_id == RagDocumentVersionEntity.id,
                RagDocumentEntity.archived_at.is_(None),
                RagChunkEntity.excluded.is_(False)).scalar() or 0)
    retrieval_rows = (db.query(RagRetrievalMetricEntity.duration_ms, RagRetrievalMetricEntity.result_count)
        .filter(RagRetrievalMetricEntity.created_at >= since,
                RagRetrievalMetricEntity.error_code.is_(None)).all())
    durations = sorted(row.duration_ms for row in retrieval_rows)
    retrieval_count = len(durations)
    return {
        "account_count": db.query(func.count(AccountEntity.id)).scalar() or 0,
        "new_accounts_7d": db.query(func.count(AccountEntity.id))
        .filter(AccountEntity.create_time >= since).scalar() or 0,
        "feedback_by_status": feedback,
        "knowledge_versions_by_status": documents,
        "published_chunk_count": published_chunks,
        "failed_index_job_count": (db.query(func.count(RagIngestionJobEntity.id))
                                   .filter(RagIngestionJobEntity.status == "FAILED").scalar() or 0),
        "retrieval_count_7d": retrieval_count,
        "no_hit_rate_7d": (sum(row.result_count == 0 for row in retrieval_rows) / retrieval_count
                            if retrieval_count else 0.0),
        "retrieval_p95_ms_7d": durations[math.ceil(retrieval_count * 0.95) - 1] if retrieval_count else None,
    }


@router.get("/feedback")
def list_feedback(
    status: Optional[str] = Query(None, regex="^(PENDING|PROCESSING|RESOLVED)$"),
    q: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _account: AccountEntity = Depends(require_admin),
):
    query = db.query(FeedbackEntity)
    if status:
        query = query.filter(FeedbackEntity.status == status)
    if q and q.strip():
        term = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{term}%"
        query = query.filter(or_(
            FeedbackEntity.content.ilike(pattern, escape="\\"),
            FeedbackEntity.contact.ilike(pattern, escape="\\"),
        ))
    count = query.count()
    rows = (query.order_by(FeedbackEntity.create_time.desc(), FeedbackEntity.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {"total": count, "items": [_feedback(item) for item in rows]}


@router.get("/feedback/{feedback_id}")
def get_feedback(
    feedback_id: int,
    db: Session = Depends(get_db),
    _account: AccountEntity = Depends(require_admin),
):
    item = db.get(FeedbackEntity, feedback_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Feedback not found")
    return _feedback(item)


@router.patch("/feedback/{feedback_id}")
def update_feedback(
    feedback_id: int,
    update: FeedbackUpdate,
    db: Session = Depends(get_db),
    account: AccountEntity = Depends(require_admin),
):
    if not update.__fields_set__:
        raise HTTPException(status_code=400, detail="No changes supplied")
    item = db.get(FeedbackEntity, feedback_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Feedback not found")
    changes = []
    if "status" in update.__fields_set__:
        if update.status is None:
            raise HTTPException(status_code=422, detail="Status cannot be empty")
        if item.status != update.status:
            changes.append("status")
            item.status = update.status
    if "admin_note" in update.__fields_set__:
        if item.admin_note != update.admin_note:
            changes.append("admin_note")
            item.admin_note = update.admin_note
    if changes:
        item.handled_by = account.id
        item.handled_at = datetime.datetime.now()
        item.update_time = item.handled_at
        db.add(AdminAuditEntity(
            actor_id=account.id, action="feedback.update", resource_type="feedback",
            resource_id=str(item.id), outcome="SUCCESS",
            change_summary=",".join(changes),
        ))
        db.commit()
        db.refresh(item)
    return _feedback(item)


@router.get("/audit")
def list_audit(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _account: AccountEntity = Depends(require_admin),
):
    query = db.query(AdminAuditEntity)
    rows = (query.order_by(AdminAuditEntity.id.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {"total": query.count(), "items": [
        {"id": row.id, "actor_id": row.actor_id, "action": row.action,
         "resource_type": row.resource_type, "resource_id": row.resource_id,
         "outcome": row.outcome, "change_summary": row.change_summary,
         "create_time": row.create_time}
        for row in rows
    ]}
