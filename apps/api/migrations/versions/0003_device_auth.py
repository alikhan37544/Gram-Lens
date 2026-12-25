"""device-link sign-in codes (ADR-023)

The Android client cannot complete a browser redirect: NitroUI 0.4.0 has no
cookie jar and no deep-link handling. The device flow stores only the hash of
the secret device code and a short, single-use user code.

Revision ID: 0003_device_auth
Revises: 0002_multiuser
Create Date: 2026-12-14
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from app.db.ddl import CREATE_DEVICE_AUTH_CODES, CREATE_DEVICE_AUTH_USER_CODE_INDEX

revision: str = "0003_device_auth"
down_revision: str | None = "0002_multiuser"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(CREATE_DEVICE_AUTH_CODES)
    op.execute(CREATE_DEVICE_AUTH_USER_CODE_INDEX)
    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', '3')"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS device_auth_codes")
    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', '2')"
    )
