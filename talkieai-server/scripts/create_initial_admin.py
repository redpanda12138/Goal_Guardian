"""Interactively create the first administrator without exposing a password in argv."""

import getpass
import uuid

from sqlalchemy import func

from app.db import SessionLocal
from app.db.account_entities import AccountEntity
from app.db.sys_entities import AdminAuditEntity
from app.services.account_service import pwd_context
from scripts.migrate_admin_foundation import migrate


def main() -> None:
    migrate()
    with SessionLocal() as db:
        active_admins = db.query(func.count(AccountEntity.id)).filter(
            AccountEntity.access_role == "ADMIN",
            AccountEntity.status == "ACTIVE",
            AccountEntity.admin_disabled_at.is_(None),
        ).scalar()
        if active_admins:
            raise RuntimeError("An active administrator already exists")
        username = input("Administrator username: ").strip()
        if not username or db.query(AccountEntity.id).filter_by(username=username).first():
            raise ValueError("Username is empty or already used")
        password = getpass.getpass("Password: ")
        confirmation = getpass.getpass("Confirm password: ")
        if len(password) < 12 or password != confirmation:
            raise ValueError("Passwords must match and contain at least 12 characters")
        account = AccountEntity(
            id=f"admin_{uuid.uuid4().hex}", username=username,
            password=pwd_context.hash(password), status="ACTIVE", access_role="ADMIN",
        )
        db.add(account)
        db.add(AdminAuditEntity(
            actor_id=account.id, action="admin.bootstrap", resource_type="admin",
            resource_id=account.id, outcome="SUCCESS", change_summary="initial administrator",
        ))
        db.commit()
    print("Initial administrator created")


if __name__ == "__main__":
    main()
