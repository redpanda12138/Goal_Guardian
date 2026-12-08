"""Authenticated service-to-service retrieval of published knowledge."""

import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, constr
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.mas.published_knowledge_retrieval import retrieve_published


router = APIRouter(prefix="/internal/rag", tags=["internal-rag"])


class RetrievalRequest(BaseModel):
    query: constr(min_length=1, max_length=1000)
    top_k: int = 3


def require_service_token(x_rag_service_token: str = Header(None)) -> None:
    expected = os.getenv("RAG_SERVICE_TOKEN", "")
    if len(expected) < 32:
        raise HTTPException(status_code=503, detail="Internal retrieval is not configured")
    if not x_rag_service_token or not hmac.compare_digest(x_rag_service_token, expected):
        raise HTTPException(status_code=403, detail="Internal retrieval access denied")


@router.post("/retrieve")
def retrieve(
    request: RetrievalRequest, db: Session = Depends(get_db),
    _service: None = Depends(require_service_token),
):
    if not 1 <= request.top_k <= 5:
        raise HTTPException(status_code=422, detail="top_k must be between 1 and 5")
    try:
        return {"items": retrieve_published(db, request.query, top_k=request.top_k)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
