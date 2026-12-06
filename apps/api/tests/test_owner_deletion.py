"""Deleted owners must not be silently recreated on restart."""

from __future__ import annotations

from app.config import Settings
from app.db import database, repo
from app.main import seed_owner


def test_deleted_owner_is_not_reseeded(settings: Settings) -> None:
    database.init_db(settings)
    with database.transaction(settings) as conn:
        database.set_meta(conn, "owner_deleted", "1")
    seed_owner(settings)
    with database.read_connection(settings) as conn:
        assert repo.first_user(conn) is None
