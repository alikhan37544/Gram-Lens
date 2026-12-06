"""Stale job recovery on startup."""

from __future__ import annotations

from datetime import timedelta

from app.config import Settings
from app.db import database, repo
from app.jobs import recover_stale_jobs
from app.utils import new_id, utc_now, utc_now_iso

from tests.conftest import TEST_HASH


def test_stale_jobs_fail_with_retryable_error(settings: Settings) -> None:
    database.init_db(settings)
    old = (utc_now() - timedelta(minutes=5)).isoformat(timespec="seconds")
    with database.transaction(settings) as conn:
        user = repo.create_user(
            conn,
            user_id="user_stale",
            email=None,
            password_hash=TEST_HASH,
            timezone="Asia/Kolkata",
        )
        meal = repo.create_meal(
            conn,
            {
                "id": new_id("meal"),
                "user_id": user["id"],
                "eaten_at": utc_now_iso(),
                "local_date": "2026-12-06",
                "status": "processing",
            },
        )
        job = repo.create_job(
            conn,
            {
                "id": new_id("job"),
                "meal_id": meal["id"],
                "idempotency_key": "stale-key",
                "status": "processing",
                "stage": "grounding",
                "heartbeat_at": old,
            },
        )
        conn.execute(
            "UPDATE jobs SET created_at = ?, heartbeat_at = ? WHERE id = ?",
            (old, old, job["id"]),
        )
    assert recover_stale_jobs(settings) == 1
    with database.read_connection(settings) as conn:
        updated = repo.get_job(conn, job["id"])
        updated_meal = repo.get_meal(conn, meal["id"], include_deleted=True)
    assert updated is not None and updated["status"] == "failed"
    assert '"retryable":true' in str(updated["error"])
    assert updated_meal is not None and updated_meal["status"] == "failed"

    assert recover_stale_jobs(settings) == 0


def test_fresh_queued_job_is_recovered_at_startup(settings: Settings) -> None:
    database.init_db(settings)
    with database.transaction(settings) as conn:
        user = repo.create_user(
            conn,
            user_id="user_queued",
            email=None,
            password_hash=TEST_HASH,
            timezone="Asia/Kolkata",
        )
        meal = repo.create_meal(
            conn,
            {
                "id": new_id("meal"),
                "user_id": user["id"],
                "eaten_at": utc_now_iso(),
                "local_date": "2026-12-06",
                "status": "processing",
            },
        )
        job = repo.create_job(
            conn,
            {
                "id": new_id("job"),
                "meal_id": meal["id"],
                "idempotency_key": "fresh-queued-key",
                "status": "queued",
                "stage": "uploaded",
            },
        )
    assert recover_stale_jobs(settings) == 1
    with database.read_connection(settings) as conn:
        updated = repo.get_job(conn, job["id"])
        updated_meal = repo.get_meal(conn, meal["id"], include_deleted=True)
    assert updated is not None and updated["status"] == "failed"
    assert updated_meal is not None and updated_meal["status"] == "failed"
