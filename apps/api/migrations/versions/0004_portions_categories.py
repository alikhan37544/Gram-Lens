"""meal categories, per-item helpings, and verbal summaries

Adds `meals.meal_category` (breakfast | lunch | dinner | snack) and
`meal_items.helpings` (default 1). Existing meals are backfilled from their
local eaten_at time; existing items default to one helping.

Revision ID: 0004_portions_categories
Revises: 0003_device_auth
Create Date: 2026-12-25
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0004_portions_categories"
down_revision: str | None = "0003_device_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    rows = op.get_bind().execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {str(row[1]) for row in rows}


def upgrade() -> None:
    bind = op.get_bind()
    meal_columns = _columns("meals")
    item_columns = _columns("meal_items")

    if "meal_category" not in meal_columns:
        op.execute(
            "ALTER TABLE meals ADD COLUMN meal_category TEXT NOT NULL DEFAULT 'snack'"
        )
    # Always backfill (not only when the column was just added): SQLite DDL is
    # non-transactional, so a crashed first attempt can leave the column with
    # the default before rows are classified. Every pre-v4 row is safe to
    # recompute from its local eaten_at time.
    from app.utils import infer_meal_category

    rows = bind.execute(
        text(
            "SELECT m.id, m.eaten_at, COALESCE(u.timezone, 'Asia/Kolkata') AS tz "
            "FROM meals m LEFT JOIN users u ON u.id = m.user_id"
        )
    ).fetchall()
    for meal_id, eaten_at, tz in rows:
        category = infer_meal_category(str(eaten_at), str(tz or "Asia/Kolkata"))
        bind.execute(
            text("UPDATE meals SET meal_category = :category WHERE id = :id"),
            {"category": category, "id": meal_id},
        )

    if "helpings" not in item_columns:
        op.execute(
            "ALTER TABLE meal_items ADD COLUMN helpings REAL NOT NULL DEFAULT 1"
        )

    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', '4')"
    )


def downgrade() -> None:
    # SQLite cannot drop columns in place reliably; the safe rollback is a
    # restore from the pre-migration backup.
    op.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', '3')"
    )
