"""multi-user scopes, roles, and Google identities

Adds the columns a single-user schema did not need. Existing rows keep working:
every pre-existing account becomes `role='owner'`, `status='active'`,
`auth_provider='password'`, with a NULL `google_sub`.

Revision ID: 0002_multiuser
Revises: 0001_initial
Create Date: 2026-12-11
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0002_multiuser"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    ("role", "TEXT NOT NULL DEFAULT 'member'"),
    ("status", "TEXT NOT NULL DEFAULT 'active'"),
    ("auth_provider", "TEXT NOT NULL DEFAULT 'password'"),
    ("google_sub", "TEXT"),
    ("last_login_at", "TEXT"),
)


def _columns(table: str) -> set[str]:
    rows = op.get_bind().execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {str(row[1]) for row in rows}


def upgrade() -> None:
    present = _columns("users")
    for name, definition in COLUMNS:
        if name not in present:
            op.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")

    # A fresh install already has the partial index from DDL_STATEMENTS; this
    # keeps upgraded databases in lockstep.
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub "
        "ON users(google_sub) WHERE google_sub IS NOT NULL"
    )
    if "source_url" not in _columns("personal_foods"):
        op.execute("ALTER TABLE personal_foods ADD COLUMN source_url TEXT")

    # The pre-multi-user account is the owner. Anything created later defaults
    # to 'member' until the owner assigns a scope.
    op.execute("UPDATE users SET role = 'owner' WHERE id = 'user_local'")
    op.execute(
        "UPDATE users SET role = 'owner' "
        "WHERE id = (SELECT id FROM users ORDER BY created_at LIMIT 1) "
        "AND NOT EXISTS (SELECT 1 FROM users WHERE role = 'owner')"
    )

    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', '2')"
    )


def downgrade() -> None:
    # SQLite cannot drop columns in place before 3.35 and the data is
    # destructive to lose; the honest downgrade is a restore from backup.
    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', '1')"
    )
