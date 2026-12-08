"""Database-backed authorization for the separate administrator API."""

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core import auth
from app.db import get_db
from app.db.account_entities import AccountEntity


def get_admin_identity(x_token: str = Header(None)) -> str:
    """Accept administrator credentials only in a header, never in a URL."""
    return auth.get_current_account(x_token)


def require_admin(
    account_id: str = Depends(get_admin_identity),
    db: Session = Depends(get_db),
) -> AccountEntity:
    account = db.get(AccountEntity, account_id)
    if (
        account is None
        or account.status != "ACTIVE"
        or account.access_role != "ADMIN"
        or account.admin_disabled_at is not None
    ):
        raise HTTPException(status_code=403, detail="Administrator access required")
    return account
