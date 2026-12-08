"""Administrator operations; ordinary user records are never exposed here."""

import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, constr
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.admin_auth import require_admin
from app.db import get_db
from app.db.account_entities import AccountEntity
from app.db.sys_entities import AdminAuditEntity, FeedbackEntity


router = APIRouter(prefix="/admin", tags=["admin"])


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


@router.get("/me")
def admin_me(account: AccountEntity = Depends(require_admin)):
    return {"id": account.id, "username": account.username, "role": "ADMIN"}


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
    return {
        "account_count": db.query(func.count(AccountEntity.id)).scalar() or 0,
        "new_accounts_7d": db.query(func.count(AccountEntity.id))
        .filter(AccountEntity.create_time >= since).scalar() or 0,
        "feedback_by_status": feedback,
    }


@router.get("/feedback")
def list_feedback(
    status: Optional[str] = Query(None, regex="^(PENDING|PROCESSING|RESOLVED)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _account: AccountEntity = Depends(require_admin),
):
    query = db.query(FeedbackEntity)
    if status:
        query = query.filter(FeedbackEntity.status == status)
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
