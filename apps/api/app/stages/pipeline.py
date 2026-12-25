"""Pipeline orchestration: Stage 1 → 2 → 3 → 4 with job progress."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, time
from typing import Any

from app.config import Settings
from app.db import database, repo
from app.errors import AppError
from app.providers.router import CostBudget, ProviderRouter
from app.stages.stage1_perception import Stage1Outcome, run_stage1
from app.stages.stage2_grounding import run_stage2
from app.stages.stage3_math import compute_meal
from app.stages.stage4_eval import record_initial_prediction
from app.utils import json_dumps, json_loads, new_id, utc_now, utc_now_iso

logger = logging.getLogger("gramlens.pipeline")


def _job_progress(
    settings: Settings, job_id: str, *, stage: str, progress: float, status: str | None = None
) -> None:
    fields: dict[str, Any] = {
        "stage": stage,
        "progress": progress,
        "heartbeat_at": utc_now_iso(),
    }
    if status:
        fields["status"] = status
    with database.transaction(settings) as conn:
        repo.update_job(conn, job_id, fields)


def _cost_budget(settings: Settings) -> CostBudget:
    now = utc_now()
    day_start = datetime.combine(now.date(), time.min, tzinfo=UTC).isoformat()
    month_start = datetime.combine(
        now.date().replace(day=1), time.min, tzinfo=UTC
    ).isoformat()
    with database.read_connection(settings) as conn:
        daily = repo.daily_cost(conn, day_start)
        monthly = repo.monthly_cost(conn, month_start)
    return CostBudget(
        daily_spent=daily,
        monthly_spent=monthly,
        daily_cap=settings.daily_cost_cap_usd,
        monthly_cap=settings.monthly_cost_cap_usd,
        meal_cap=settings.max_cost_per_meal_usd,
    )


def _photo_bytes(settings: Settings, photos: list[dict[str, Any]]) -> list[bytes]:
    import os

    blobs: list[bytes] = []
    for photo in photos:
        path = photo["path"]
        resolved = path if os.path.isabs(path) else str(settings.data_dir / path)
        try:
            with open(resolved, "rb") as handle:
                blobs.append(handle.read())
        except OSError as exc:
            raise AppError(
                "internal_error",
                "A saved photo could not be read for analysis.",
                status_code=500,
                retryable=True,
            ) from exc
    return blobs


def _fail(settings: Settings, job_id: str, meal_id: str, error: AppError) -> None:
    payload = {
        "code": error.code,
        "message": error.message,
        "retryable": error.retryable,
    }
    with database.transaction(settings) as conn:
        repo.update_meal(
            conn, meal_id, _meal_user(conn, meal_id), {"status": "failed"}
        )
        repo.update_job(
            conn,
            job_id,
            {
                "status": "failed",
                "error": json_dumps(payload),
                "heartbeat_at": utc_now_iso(),
            },
        )


def _meal_user(conn: Any, meal_id: str) -> str:
    meal = repo.get_meal(conn, meal_id, include_deleted=True)
    return str(meal["user_id"]) if meal else ""


def _save_results(
    settings: Settings,
    *,
    meal_id: str,
    user_id: str,
    job_id: str,
    meal: dict[str, Any],
    stage1: Stage1Outcome,
    grounding: dict[str, Any],
    math_result: dict[str, Any],
) -> None:
    title = (stage1.data.get("meal") or {}).get("title")
    if not title:
        names = [item.get("name") for item in math_result["items"][:3]]
        title = ", ".join(name for name in names if name) or "Meal"
    note_used = (stage1.data.get("meal") or {}).get("note_used")
    note = meal.get("note") or note_used
    with database.transaction(settings) as conn:
        repo.delete_meal_items(conn, meal_id)
        for grounded, computed in zip(grounding["items"], math_result["items"], strict=False):
            stored_per_100g = dict(computed.get("per_100g") or {})
            if stored_per_100g:
                stored_per_100g["_baseline_oil_g_per_100g"] = float(
                    grounded.get("baseline_oil_g_per_100g") or 0.0
                )
                stored_per_100g["_gravy"] = grounded.get("gravy")
            repo.insert_meal_item(
                conn,
                {
                    "id": new_id("mi"),
                    "meal_id": meal_id,
                    "temp_id": grounded.get("temp_id"),
                    "name": computed.get("name") or grounded.get("name"),
                    "brand": grounded.get("brand"),
                    "grams": computed["grams"],
                    "grams_low": computed["grams_range"][0],
                    "grams_high": computed["grams_range"][1],
                    "unit": grounded.get("unit"),
                    "per_100g": stored_per_100g,
                    "source": grounded.get("source") or "none",
                    "source_id": grounded.get("source_id"),
                    "photo_ids": [],
                    "helpings": float(grounded.get("helpings") or 1.0),
                    "eaten_fraction": computed["eaten_fraction"],
                    "evidence": grounded.get("evidence"),
                    "confidence": computed["confidence"],
                    "oil_delta_g": computed["oil_delta_g"],
                    "oil_basis": computed.get("oil_basis") or "unknown",
                    "cooking_method": grounded.get("preparation"),
                    "state": "cooked",
                },
            )
        repo.update_meal(
            conn,
            meal_id,
            user_id,
            {
                "title": title,
                "note": note or meal.get("note"),
                "status": "review",
                "oil_level": meal.get("oil_level") or "standard",
            },
        )
        record_initial_prediction(
            conn,
            settings,
            meal_id=meal_id,
            user_id=user_id,
            stage1=stage1.data,
            grounding=grounding,
            math_result=math_result,
            provider=stage1.provider,
            model=stage1.model,
            fallback_used=stage1.fallback_used,
            cost_usd=stage1.cost_usd,
            allowance_usd=stage1.allowance_usd,
            latency_ms=stage1.latency_ms,
            prompt_version=stage1.prompt_version,
            schema_version=stage1.schema_version,
        )
        repo.update_job(
            conn,
            job_id,
            {
                "status": "done",
                "stage": "done",
                "progress": 1.0,
                "provider": stage1.provider,
                "cost_usd": stage1.cost_usd,
                "allowance_usd": stage1.allowance_usd,
                "heartbeat_at": utc_now_iso(),
                "error": None,
            },
        )


async def run_pipeline(settings: Settings, *, meal_id: str, job_id: str) -> None:
    _job_progress(settings, job_id, stage="uploaded", progress=0.05, status="processing")
    with database.read_connection(settings) as conn:
        meal = repo.get_meal(conn, meal_id, include_deleted=True)
        if meal is None:
            raise AppError("not_found", "Meal not found.", status_code=404)
        user_id = meal["user_id"]
        photos = repo.list_meal_photos(conn, meal_id)
        kitchenware = repo.list_kitchenware(conn, user_id)
    metadata = json_loads(meal.get("capture_meta_json"), {})
    if not isinstance(metadata, dict):
        metadata = {}
    metadata = metadata.get("metadata", {})
    if not isinstance(metadata, dict):
        metadata = {}
    roles = [photo["role"] for photo in photos]
    blobs = _photo_bytes(settings, photos)

    try:
        _job_progress(settings, job_id, stage="perceiving", progress=0.2)
        router = ProviderRouter(settings, budget=_cost_budget(settings))
        stage1 = await run_stage1(
            settings,
            meal_id=meal_id,
            images=blobs,
            photo_roles=roles,
            metadata=metadata,
            kitchenware=kitchenware,
            router=router,
            session_id=meal_id,
        )

        _job_progress(settings, job_id, stage="grounding", progress=0.55)
        with database.transaction(settings) as conn:
            grounding = run_stage2(
                conn,
                settings,
                user_id=user_id,
                meal_id=meal_id,
                stage1=stage1.data,
                metadata=metadata,
                kitchenware=kitchenware,
            )

        _job_progress(settings, job_id, stage="calculating", progress=0.8)
        math_result = compute_meal(
            grounding["items"],
            oil_level=meal.get("oil_level") or "standard",
            eating_context=(stage1.data.get("meal") or {}).get("eating_context", "home"),
            ambiguities=grounding.get("ambiguities") or [],
        )
        for computed, grounded in zip(
            math_result["items"], grounding["items"], strict=False
        ):
            computed["name"] = grounded.get("name")
            computed["source"] = grounded.get("source")
            computed["source_id"] = grounded.get("source_id")
            computed["source_label"] = grounded.get("source_label")
            computed["unit"] = grounded.get("unit")
            computed["helpings"] = float(grounded.get("helpings") or 1.0)
            computed["is_user_corrected"] = False

        _save_results(
            settings,
            meal_id=meal_id,
            user_id=user_id,
            job_id=job_id,
            meal=meal,
            stage1=stage1,
            grounding=grounding,
            math_result=math_result,
        )
    except AppError as exc:
        _fail(settings, job_id, meal_id, exc)
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("pipeline failed meal_id=%s job_id=%s", meal_id, job_id)
        error = AppError(
            "internal_error",
            "Analysis failed. Your photos are saved; please retry.",
            status_code=500,
            retryable=True,
        )
        _fail(settings, job_id, meal_id, error)
        raise error from exc
