"""Database-backed authorization for the separate administrator API."""

import jwt
from typing import Tuple

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core import auth
from app.db import get_db
from app.db.account_entities import AccountEntity


def get_admin_identity(x_token: str = Header(None)) -> Tuple[str, int]:
    """Accept administrator credentials only in a header, never in a URL."""
    account_id = auth.get_current_account(x_token)
    payload = jwt.decode(x_token, auth.token_secret, algorithms=[auth.algorithm])
    version = payload.get("admin_version")
    if type(version) is not int or version < 0:
        raise HTTPException(status_code=401, detail="Invalid administrator token")
    return account_id, version


def require_admin(
    identity: Tuple[str, int] = Depends(get_admin_identity),
    db: Session = Depends(get_db),
) -> AccountEntity:
    account_id, token_version = identity
    account = db.get(AccountEntity, account_id)
    if (
        account is None
        or account.status != "ACTIVE"
        or account.access_role != "ADMIN"
        or account.admin_disabled_at is not None
    ):
        raise HTTPException(status_code=403, detail="Administrator access required")
    if account.admin_token_version != token_version:
        raise HTTPException(status_code=401, detail="Administrator token revoked")
    return account
