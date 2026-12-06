"""initial canonical schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-06
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from app.db.ddl import APP_SCHEMA_VERSION, DDL_STATEMENTS, DROP_STATEMENTS

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for statement in DDL_STATEMENTS:
        op.execute(statement)
    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) "
        f"VALUES('schema_version', '{APP_SCHEMA_VERSION}')"
    )


def downgrade() -> None:
    for statement in DROP_STATEMENTS:
        op.execute(statement)
