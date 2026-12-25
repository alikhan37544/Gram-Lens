"""Convert database rows into the public meal response shapes."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from app.db import repo
from app.stages.stage3_math import (
    compute_from_stored,
    compute_totals,
    energy_check,
)
from app.utils import json_loads, normalize_meal_category

_STATUS_MAP = {
    "draft": "review",
    "review": "review",
    "saved": "saved",
    "processing": "processing",
    "failed": "failed",
}


def _item_row_to_computed(row: dict[str, Any]) -> dict[str, Any]:
    source = row.get("source") or "none"
    per_100g = json_loads(row.get("per_100g_json"), {}) or {}
    per_100g = {
        key: value for key, value in per_100g.items() if not key.startswith("_")
    }
    if source == "none" or not per_100g:
        per_100g = None
    grams = float(row.get("grams") or 0)
    helpings = float(row.get("helpings") or 1.0)
    if helpings <= 0:
        helpings = 1.0
    low = row.get("grams_low")
    high = row.get("grams_high")
    grams_range = [float(low), float(high)] if low is not None and high is not None else None
    confidence = float(row.get("confidence") or 0)
    oil_delta = float(row.get("oil_delta_g") or 0)
    oil_basis = row.get("oil_basis") or "unknown"
    flags: list[str] = []
    if source == "none":
        flags.append("unresolved")
    if oil_delta > 0.01:
        flags.append("oil_adjusted")
    if oil_basis == "unknown" and oil_delta > 0.01:
        flags.append("oil_estimate")
    if per_100g and energy_check(per_100g)[0]:
        flags.append("energy_mismatch")
    if source != "none" and 0.5 <= confidence < 0.78:
        flags.append("confirm_match")
    computed = compute_from_stored(
        name=row.get("name") or "",
        per_100g=per_100g,
        grams=grams,
        grams_range=grams_range,
        eaten_fraction=float(row.get("eaten_fraction") or 1.0),
        oil_delta_g=oil_delta,
        oil_basis=oil_basis,
        source=source,
        grams_source="vlm",
        confidence=confidence,
        flags=flags,
    )
    computed.update(
        {
            "id": row["id"],
            "temp_id": row["temp_id"],
            "name": row["name"],
            "brand": row.get("brand"),
            "unit": row.get("unit"),
            "source": source,
            "source_id": row.get("source_id"),
            "source_label": _source_label(source),
            "is_user_corrected": bool(row.get("is_user_corrected")),
            "evidence": row.get("evidence"),
            "oil_basis": oil_basis,
            "oil_delta_g": round(oil_delta, 1),
            "helpings": helpings,
            "grams_per_helping": round(grams / helpings, 1),
        }
    )
    return computed


def _source_label(source: str) -> str:
    from app.db.nutrition import source_label

    return source_label(source)


def _meal_meta(meal: dict[str, Any]) -> dict[str, Any]:
    meta = json_loads(meal.get("capture_meta_json"), {}) or {}
    return meta if isinstance(meta, dict) else {}


def _initial(meal: dict[str, Any]) -> dict[str, Any]:
    initial = json_loads(meal.get("initial_prediction_json"), {}) or {}
    return initial if isinstance(initial, dict) else {}


def _fallback_used(meal: dict[str, Any], settings: Any) -> bool:
    meta = _meal_meta(meal)
    if "_fallback_used" in meta:
        return bool(meta["_fallback_used"])
    initial = _initial(meal)
    if "fallback_used" in initial:
        return bool(initial["fallback_used"])
    provider = meal.get("provider")
    return bool(provider and settings is not None and provider != settings.vlm_provider)


# Most Stage 1/2/3 warnings are useful in the eval trace but poor UI copy: they
# restate a guess the app already made (oil estimate, closest local match,
# scale-vs-visual delta, energy rounding). Keep them server-side in
# `initial_prediction_json`, and suppress only those known boilerplate
# templates here so genuine evidence conflicts still reach the reviewer.
_NOISY_WARNING_PATTERNS = (
    re.compile(r"^Oil is estimated\. Adjust if", re.I),
    re.compile(r"^Published energy does not match", re.I),
    re.compile(r"^Energy was missing;", re.I),
    re.compile(r"^Scale \(.+\) and visual estimate \(.+\) differ; scale was used\.$", re.I),
    re.compile(r"^No confident local match for .+; search or enter a food\.$", re.I),
    re.compile(r"^No exact local record for .+; using the closest .+ match", re.I),
    re.compile(r"^Best local match for .+; check it\.$", re.I),
    re.compile(r"^Dropped .+ with no usable weight\.$", re.I),
    re.compile(r"^\d+ item\(s\) need a food match before the total is final\.$", re.I),
    re.compile(r"^Synthetic .+", re.I),
)


def _warnings(meal: dict[str, Any]) -> list[str]:
    initial = _initial(meal)
    collected: list[str] = []
    grounding = initial.get("grounding") or {}
    for warning in grounding.get("warnings") or []:
        collected.append(str(warning))
    stage3 = initial.get("stage3") or {}
    for warning in stage3.get("warnings") or []:
        collected.append(str(warning))
    kept: list[str] = []
    for warning in collected:
        text = warning.strip()
        if not text:
            continue
        if any(pattern.search(text) for pattern in _NOISY_WARNING_PATTERNS):
            continue
        if text not in kept:
            kept.append(text)
    return kept[:2]


def _ambiguities(meal: dict[str, Any]) -> list[dict[str, Any]]:
    initial = _initial(meal)
    stage1 = initial.get("stage1") or {}
    kept = []
    for ambiguity in stage1.get("ambiguities") or []:
        if isinstance(ambiguity, dict) and ambiguity.get("impact") not in (None, "high"):
            continue
        kept.append(ambiguity)
    return kept[:2]


def _meal_category(meal: dict[str, Any]) -> str:
    return normalize_meal_category(
        meal.get("meal_category"), meal.get("eaten_at") or ""
    )


def _helping_text(helpings: float) -> str | None:
    value = float(helpings or 1.0)
    if abs(value - 1.0) < 0.05:
        return None
    if abs(value - round(value)) < 0.05:
        number = str(int(round(value)))
    else:
        number = f"{value:.1f}".rstrip("0").rstrip(".")
    unit = "helping" if value <= 1.0 else "helpings"
    return f"{number} {unit}"


def _meal_summary(items: list[dict[str, Any]]) -> str:
    """One plain sentence describing what is on the plate.

    Deterministic and grounded only in item names/helpings: no model call and
    no numbers that could disagree with the totals card.
    """

    parts: list[str] = []
    for item in items:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        helping_text = _helping_text(float(item.get("helpings") or 1.0))
        parts.append(f"{helping_text} of {name}" if helping_text else name)
    if not parts:
        return ""
    if len(parts) > 6:
        shown = parts[:5]
        return f"{', '.join(shown)} and {len(parts) - 5} more"
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return f"{', '.join(parts[:-1])} and {parts[-1]}"


def _status(meal: dict[str, Any]) -> str:
    return _STATUS_MAP.get(str(meal.get("status") or "review"), "review")


def serialize_meal(
    conn: sqlite3.Connection, meal: dict[str, Any], settings: Any = None
) -> dict[str, Any]:
    item_rows = repo.list_meal_items(conn, meal["id"])
    computed_items = [_item_row_to_computed(row) for row in item_rows]
    summary = _meal_summary(computed_items)
    items = sorted(
        computed_items,
        key=lambda item: (float(item.get("confidence") or 0), item.get("name") or ""),
    )
    if items:
        totals, totals_range = compute_totals(items)
        confidence = round(
            sum(float(item.get("confidence") or 0) for item in items) / len(items), 2
        )
    else:
        totals = json_loads(meal.get("totals_json"), {}) or {
            "kcal": 0.0,
            "protein_g": 0.0,
            "carb_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "sodium_mg": 0.0,
        }
        totals_range = json_loads(meal.get("totals_range_json"), {}) or {}
        confidence = 0.0
    photos = [
        {
            "id": photo["id"],
            "role": photo["role"],
            "url": f"/api/photos/{photo['id']}",
        }
        for photo in repo.list_meal_photos(conn, meal["id"])
    ]
    return {
        "id": meal["id"],
        "status": _status(meal),
        "eaten_at": meal["eaten_at"],
        "local_date": meal["local_date"],
        "title": meal.get("title"),
        "summary": summary,
        "meal_category": _meal_category(meal),
        "note": meal.get("note"),
        "oil_level": meal.get("oil_level") or "standard",
        "scale_mode": meal.get("scale_mode") or "auto",
        "provider": meal.get("provider"),
        "model": meal.get("model"),
        "fallback_used": _fallback_used(meal, settings),
        "confidence": confidence,
        "cost_usd": round(float(meal.get("cost_usd") or 0), 8),
        "latency_ms": meal.get("latency_ms"),
        "photos": photos,
        "items": items,
        "totals": {key: round(float(value or 0), 1) for key, value in totals.items()},
        "totals_range": totals_range,
        "warnings": _warnings(meal),
        "ambiguities": _ambiguities(meal),
    }


def serialize_summary(
    conn: sqlite3.Connection, meal: dict[str, Any], settings: Any = None
) -> dict[str, Any]:
    item_rows = repo.list_meal_items(conn, meal["id"])
    if item_rows:
        items = [_item_row_to_computed(row) for row in item_rows]
        totals, _ = compute_totals(items)
        confidence = round(
            sum(float(item.get("confidence") or 0) for item in items) / len(items), 2
        )
        summary = _meal_summary(items)
    else:
        items = []
        totals = json_loads(meal.get("totals_json"), {}) or {
            "kcal": 0.0,
            "protein_g": 0.0,
            "carb_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "sodium_mg": 0.0,
        }
        confidence = 0.0
        summary = ""
    photos = repo.list_meal_photos(conn, meal["id"])
    stored_range = json_loads(meal.get("totals_range_json"), {}) or {}
    totals_range = {
        key: [round(float(values[0] or 0), 1), round(float(values[1] or 0), 1)]
        for key, values in stored_range.items()
        if isinstance(values, list) and len(values) == 2
    }
    return {
        "id": meal["id"],
        "status": _status(meal),
        "eaten_at": meal["eaten_at"],
        "local_date": meal["local_date"],
        "title": meal.get("title"),
        "summary": summary,
        "meal_category": _meal_category(meal),
        "confidence": confidence,
        "provider": meal.get("provider"),
        "model": meal.get("model"),
        "fallback_used": _fallback_used(meal, settings),
        "cost_usd": round(float(meal.get("cost_usd") or 0), 8),
        "latency_ms": meal.get("latency_ms"),
        "photo_url": f"/api/photos/{photos[0]['id']}" if photos else None,
        "item_count": len(item_rows),
        "totals": {key: round(float(value or 0), 1) for key, value in totals.items()},
        "totals_range": totals_range,
    }


def totals_from_meals(
    summaries: list[dict[str, Any]], meals: list[dict[str, Any]]
) -> tuple[dict[str, float], dict[str, list[float]]]:
    totals = {
        "kcal": 0.0,
        "protein_g": 0.0,
        "carb_g": 0.0,
        "fat_g": 0.0,
        "fiber_g": 0.0,
        "sodium_mg": 0.0,
    }
    ranges = {"kcal": [0.0, 0.0], "protein_g": [0.0, 0.0], "carb_g": [0.0, 0.0],
              "fat_g": [0.0, 0.0]}
    for summary, meal in zip(summaries, meals, strict=False):
        for key in totals:
            totals[key] += float(summary["totals"].get(key) or 0)
        stored_range = json_loads(meal.get("totals_range_json"), {}) or {}
        for key in ranges:
            values = stored_range.get(key) or [0.0, 0.0]
            ranges[key][0] += float(values[0] or 0)
            ranges[key][1] += float(values[1] or 0)
    return (
        {key: round(value, 1) for key, value in totals.items()},
        {key: [round(value[0], 1), round(value[1], 1)] for key, value in ranges.items()},
    )


