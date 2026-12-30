"""Apply the additive administrator and feedback schema migration.

Run from talkieai-server before starting a backend with administrator routes.
This script does not delete or replace existing records.
"""

from sqlalchemy import inspect, text

from app.db import engine
from app.db.sys_entities import AdminAuditEntity


def migrate() -> None:
    changes = {
        "account": {
            "access_role": "VARCHAR(16) NOT NULL DEFAULT 'USER'",
            "admin_disabled_at": "TIMESTAMP NULL",
            "admin_token_version": "INTEGER NOT NULL DEFAULT 0",
        },
        "sys_feedback": {
            "status": "VARCHAR(16) NOT NULL DEFAULT 'PENDING'",
            "admin_note": "TEXT NULL",
            "handled_by": "VARCHAR(80) NULL",
            "handled_at": "TIMESTAMP NULL",
            "update_time": "TIMESTAMP NULL",
        },
    }
    with engine.begin() as connection:
        inspector = inspect(connection)
        for table, fields in changes.items():
            if not inspector.has_table(table):
                raise RuntimeError(f"Required table is missing: {table}")
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in fields.items():
                if name not in existing:
                    connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {definition}"))
        AdminAuditEntity.__table__.create(bind=connection, checkfirst=True)


if __name__ == "__main__":
    migrate()
    print("Administrator schema is ready")
