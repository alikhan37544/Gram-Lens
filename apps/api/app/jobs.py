"""In-process asyncio job runner with heartbeat and stale recovery."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import timedelta

from app.config import Settings
from app.db import database, repo
from app.errors import AppError
from app.stages.pipeline import run_pipeline
from app.utils import json_dumps, utc_now, utc_now_iso

logger = logging.getLogger("gramlens.jobs")
_background_tasks: set[asyncio.Task[None]] = set()
STALE_AFTER_SECONDS = 60


def _error_payload(error: AppError) -> str:
    return json_dumps(
        {"code": error.code, "message": error.message, "retryable": error.retryable}
    )


async def run_job(settings: Settings, job_id: str) -> None:
    with database.transaction(settings) as conn:
        job = repo.get_job(conn, job_id)
        if job is None or job["status"] == "done":
            return
        repo.update_job(
            conn,
            job_id,
            {
                "status": "processing",
                "stage": "uploaded",
                "progress": 0.02,
                "attempts": int(job.get("attempts") or 0) + 1,
                "heartbeat_at": utc_now_iso(),
            },
        )
        meal_id = job["meal_id"]
        repo.update_meal(
            conn,
            meal_id,
            _user_for_meal(conn, meal_id),
            {"status": "processing"},
        )
    try:
        await run_pipeline(settings, meal_id=meal_id, job_id=job_id)
    except AppError as exc:
        _mark_failed(settings, job_id, meal_id, exc)
    except Exception as exc:  # noqa: BLE001
        logger.exception("job failed job_id=%s meal_id=%s", job_id, meal_id)
        _mark_failed(
            settings,
            job_id,
            meal_id,
            AppError(
                "internal_error",
                "Analysis failed. Your photos are saved; please retry.",
                status_code=500,
                retryable=True,
            ),
        )
        raise exc


def _user_for_meal(conn: object, meal_id: str) -> str:
    meal = repo.get_meal(conn, meal_id, include_deleted=True)  # type: ignore[arg-type]
    return str(meal["user_id"]) if meal else ""


def _mark_failed(settings: Settings, job_id: str, meal_id: str, error: AppError) -> None:
    with database.transaction(settings) as conn:
        user_id = _user_for_meal(conn, meal_id)
        if user_id:
            repo.update_meal(conn, meal_id, user_id, {"status": "failed"})
        repo.update_job(
            conn,
            job_id,
            {
                "status": "failed",
                "error": _error_payload(error),
                "heartbeat_at": utc_now_iso(),
            },
        )


async def enqueue_job(settings: Settings, job_id: str) -> None:
    if settings.run_jobs_inline:
        await run_job(settings, job_id)
        return
    task = asyncio.create_task(run_job(settings, job_id))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


def recover_stale_jobs(settings: Settings) -> int:
    cutoff = (utc_now() - timedelta(seconds=STALE_AFTER_SECONDS)).isoformat(timespec="seconds")
    recovered = 0
    with database.transaction(settings) as conn:
        for job in repo.stale_jobs(conn, cutoff):
            payload = json_dumps(
                {
                    "code": "provider_timeout",
                    "message": "Analysis was interrupted. Your photos are saved; retry.",
                    "retryable": True,
                }
            )
            repo.update_job(
                conn,
                job["id"],
                {
                    "status": "failed",
                    "error": payload,
                    "heartbeat_at": utc_now_iso(),
                },
            )
            meal = repo.get_meal(conn, job["meal_id"], include_deleted=True)
            if meal:
                repo.update_meal(
                    conn, job["meal_id"], meal["user_id"], {"status": "failed"}
                )
            recovered += 1
    if recovered:
        logger.warning("recovered %s stale analysis job(s)", recovered)
    return recovered


def job_error(job: dict[str, object]) -> dict[str, object] | None:
    raw = job.get("error")
    if not raw:
        return None
    try:
        value = json.loads(str(raw))
    except ValueError:
        return {"code": "internal_error", "message": "Analysis failed.", "retryable": True}
    if isinstance(value, dict):
        return {
            "code": value.get("code", "internal_error"),
            "message": value.get("message", "Analysis failed."),
            "retryable": bool(value.get("retryable", True)),
        }
    return {"code": "internal_error", "message": "Analysis failed.", "retryable": True}
