"""initial canonical schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-06
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from app.db.ddl import DROP_STATEMENTS

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ddl_statements() -> list[str]:
    # Imported here so this revision keeps describing schema 1 even after
    # `ddl.py` moves on to a newer version.
    from app.db import ddl

    # The partial google_sub index belongs to schema 2: on an existing schema-1
    # users table the column does not exist yet, and 0002 adds both. Fresh
    # installs still get the index from 0002 immediately afterwards.
    return [
        statement
        for statement in ddl.DDL_STATEMENTS
        if statement != ddl.CREATE_USERS_GOOGLE_SUB_INDEX
    ]


def upgrade() -> None:
    for statement in _ddl_statements():
        op.execute(statement)
    # Pin the version this revision represents. Do not import
    # APP_SCHEMA_VERSION here: it moves with the code and would make an old
    # revision stamp a database as newer than it is.
    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) "
        "VALUES('schema_version', '1')"
    )


def downgrade() -> None:
    for statement in DROP_STATEMENTS:
        op.execute(statement)
