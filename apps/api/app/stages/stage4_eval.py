"""Stage 4 — persist eval data and corrections for later replay."""

from __future__ import annotations

import sqlite3
from typing import Any

from app.config import Settings
from app.db import repo
from app.utils import json_dumps, utc_now_iso


def record_initial_prediction(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    meal_id: str,
    user_id: str,
    stage1: dict[str, Any],
    grounding: dict[str, Any],
    math_result: dict[str, Any],
    provider: str,
    model: str,
    fallback_used: bool,
    cost_usd: float,
    allowance_usd: float | None,
    latency_ms: int,
    prompt_version: str,
    schema_version: str,
) -> None:
    payload = {
        "stage1": stage1,
        "grounding": {
            "items": grounding.get("items"),
            "warnings": grounding.get("warnings"),
            "db_version": grounding.get("db_version"),
        },
        "stage3": {
            "items": math_result.get("items"),
            "totals": math_result.get("totals"),
            "totals_range": math_result.get("totals_range"),
            "warnings": math_result.get("warnings"),
        },
        "provider": provider,
        "model": model,
        "fallback_used": fallback_used,
        "cost_usd": cost_usd,
        "allowance_usd": allowance_usd,
        "latency_ms": latency_ms,
        "prompt_version": prompt_version,
        "schema_version": schema_version,
        "db_version": grounding.get("db_version"),
        "created_at": utc_now_iso(),
    }
    repo.update_meal(
        conn,
        meal_id,
        user_id,
        {
            "initial_prediction_json": json_dumps(payload),
            "provider": provider,
            "model": model,
            "prompt_version": prompt_version,
            "schema_version": schema_version,
            "db_version": grounding.get("db_version"),
            "cost_usd": cost_usd,
            "allowance_usd": allowance_usd,
            "latency_ms": latency_ms,
            "totals_json": json_dumps(math_result.get("totals") or {}),
            "totals_range_json": json_dumps(math_result.get("totals_range") or {}),
        },
    )


def record_final_corrections(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    meal_id: str,
    user_id: str,
    items: list[dict[str, Any]],
    totals: dict[str, Any],
    totals_range: dict[str, Any],
) -> None:
    del settings
    repo.update_meal(
        conn,
        meal_id,
        user_id,
        {
            "user_corrected_items_json": json_dumps(items),
            "totals_json": json_dumps(totals),
            "totals_range_json": json_dumps(totals_range),
            "status": "saved",
        },
    )


def build_eval_record(meal: dict[str, Any]) -> dict[str, Any]:
    return {
        "meal_id": meal["id"],
        "provider": meal.get("provider"),
        "model": meal.get("model"),
        "prompt_version": meal.get("prompt_version"),
        "schema_version": meal.get("schema_version"),
        "db_version": meal.get("db_version"),
        "cost_usd": meal.get("cost_usd"),
        "latency_ms": meal.get("latency_ms"),
        "initial_prediction_json": meal.get("initial_prediction_json"),
        "user_corrected_items_json": meal.get("user_corrected_items_json"),
    }


def delete_eval_raw(settings: Settings, meal_id: str) -> None:
    import shutil

    folder = (settings.data_dir / "eval" / "raw" / meal_id).resolve()
    root = (settings.data_dir / "eval" / "raw").resolve()
    if root in folder.parents and folder.is_dir():
        shutil.rmtree(folder, ignore_errors=True)
