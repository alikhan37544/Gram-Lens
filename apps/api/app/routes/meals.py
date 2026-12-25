"""Meal analysis, review, edit, list, delete, and demo routes."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.auth import require_csrf, require_user
from app.config import REPO_ROOT, Settings
from app.db import database, repo
from app.db.nutrition import NutritionDB
from app.errors import AppError
from app.image_utils import delete_meal_folder, delete_photo_files, store_photos
from app.jobs import enqueue_job
from app.models import (
    AnalyzeMetadata,
    AnalyzeResponse,
    MealCategory,
    MealOut,
    MealsResponse,
    PatchMealRequest,
    RepeatMealRequest,
    TodayResponse,
)
from app.providers.mock import mock_stage1_payload
from app.serializers import serialize_meal, serialize_summary, totals_from_meals
from app.stages.stage3_math import (
    compute_from_stored,
    compute_meal,
    compute_oil_delta,
    compute_totals,
    effective_grams,
    oil_target_per_100g,
)
from app.stages.stage4_eval import delete_eval_raw, record_final_corrections
from app.utils import (
    infer_meal_category,
    json_dumps,
    json_loads,
    local_date_for,
    new_id,
    normalize_meal_category,
    normalize_name,
    parse_datetime,
    utc_now_iso,
)

router = APIRouter(prefix="/api/meals", tags=["meals"])

_SCALE_MODES = {"cumulative", "direct", "manual"}
_ALLOWED_ROLES = {"top_down", "angle_45", "scale", "label", "leftover", "other"}


def _upload_list(form: Any) -> list[UploadFile]:
    uploads: list[UploadFile] = []
    for key in ("photos", "photos[]"):
        for value in form.getlist(key):
            if isinstance(value, UploadFile):
                uploads.append(value)
    return uploads


def _parse_metadata(form: Any) -> AnalyzeMetadata:
    raw = form.get("metadata")
    if not isinstance(raw, str) or not raw.strip():
        raise AppError("bad_request", "metadata field is required.", status_code=400)
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise AppError("bad_request", "metadata is not valid JSON.", status_code=400) from exc
    try:
        return AnalyzeMetadata.model_validate(parsed)
    except ValidationError as exc:
        first = exc.errors()[0] if exc.errors() else {}
        message = first.get("msg", "Invalid metadata.")
        return_error = AppError("bad_request", f"metadata: {message}", status_code=400)
        raise return_error from exc


def _roles_for(metadata: AnalyzeMetadata, count: int) -> list[str]:
    roles: list[str] = []
    for index in range(count):
        if index < len(metadata.photos):
            role = metadata.photos[index].role
        elif index == 0:
            role = "top_down"
        else:
            role = "other"
        if role not in _ALLOWED_ROLES:
            raise AppError("bad_request", f"Unsupported photo role: {role}", status_code=400)
        roles.append(role)
    return roles


def _payload_hash(
    metadata: AnalyzeMetadata, uploads: list[tuple[bytes, str]]
) -> str:
    digest = hashlib.sha256()
    payload = metadata.model_dump(mode="json", exclude={"idempotency_key"})
    # photo_id is a client-side label that the server does not use; retrying
    # with the same bytes must not become a different payload.
    for photo in payload.get("photos") or []:
        photo.pop("photo_id", None)
    digest.update(json_dumps(payload).encode("utf-8"))
    for data, role in uploads:
        digest.update(role.encode("utf-8"))
        digest.update(hashlib.sha256(data).digest())
    return digest.hexdigest()


def _eaten_at(metadata: AnalyzeMetadata, tz_name: str) -> tuple[str, str]:
    try:
        local_tz = ZoneInfo(tz_name)
    except Exception as exc:  # noqa: BLE001 - bad user timezone falls back to error
        raise AppError("bad_request", "Unknown timezone.", status_code=400) from exc
    if metadata.eaten_at:
        try:
            value = parse_datetime(metadata.eaten_at, tz_name).astimezone(local_tz)
        except ValueError as exc:
            raise AppError("bad_request", "eaten_at must be ISO-8601.", status_code=400) from exc
        ISO = value.isoformat(timespec="seconds")
    else:
        ISO = datetime.now(local_tz).isoformat(timespec="seconds")
    return ISO, local_date_for(ISO, tz_name)


def _check_cost_caps(settings: Settings, conn: sqlite3.Connection) -> None:
    now = datetime.now(ZoneInfo("UTC"))
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)
    if repo.monthly_cost(conn, month_start.isoformat()) >= settings.monthly_cost_cap_usd:
        raise AppError(
            "rate_limited",
            "Monthly cost cap reached. Analysis is paused; you can still view saved meals.",
            status_code=429,
            retryable=True,
        )
    if repo.daily_cost(conn, day_start.isoformat()) >= settings.daily_cost_cap_usd:
        raise AppError(
            "rate_limited",
            "Daily cost cap reached. Try again tomorrow.",
            status_code=429,
            retryable=True,
        )


def _check_user_quota(
    settings: Settings, conn: sqlite3.Connection, user: dict
) -> None:
    """Keep one tester from spending the shared provider budget.

    The global caps above protect the bill; these protect fairness. Both are
    needed once more than one account exists (ADR-014).
    """

    tz_name = user.get("timezone") or settings.timezone
    local_midnight = datetime.now(ZoneInfo(tz_name)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    day_start_utc = local_midnight.astimezone(ZoneInfo("UTC"))
    if (
        repo.count_user_meals_since(conn, user["id"], day_start_utc.isoformat())
        >= settings.per_user_daily_meals
    ):
        raise AppError(
            "rate_limited",
            f"Daily limit of {settings.per_user_daily_meals} analyses reached. Try again tomorrow.",
            status_code=429,
            retryable=True,
        )
    if (
        repo.user_cost_since(conn, user["id"], day_start_utc.isoformat())
        >= settings.per_user_daily_cost_cap_usd
    ):
        raise AppError(
            "rate_limited",
            "Your analysis allowance for today is used up. Try again tomorrow.",
            status_code=429,
            retryable=True,
        )


def _cleanup_meal(settings: Settings, meal_id: str, user_id: str) -> None:
    try:
        with database.transaction(settings) as conn:
            repo.delete_meal_children(conn, meal_id)
            conn.execute("DELETE FROM meals WHERE id = ?", (meal_id,))
    except sqlite3.Error:
        pass
    delete_meal_folder(settings, user_id, meal_id)


@router.post("/analyze", response_model=AnalyzeResponse, status_code=202)
async def analyze(
    request: Request,
    response: Response,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> AnalyzeResponse:
    settings: Settings = request.app.state.settings
    try:
        form = await request.form()
    except Exception as exc:  # noqa: BLE001
        raise AppError("bad_request", "Could not parse multipart form.", status_code=400) from exc
    metadata = _parse_metadata(form)
    files = _upload_list(form)
    max_photos = (
        settings.max_photos_scale_mode
        if metadata.scale_mode in _SCALE_MODES
        else settings.max_photos_per_meal
    )
    if not files:
        raise AppError("bad_request", "At least one photo is required.", status_code=400)
    if len(files) > max_photos:
        raise AppError(
            "bad_request",
            f"Too many photos ({len(files)}); this mode allows {max_photos}.",
            status_code=400,
        )
    roles = _roles_for(metadata, len(files))
    max_bytes = settings.max_upload_mb * 1024 * 1024
    uploads: list[tuple[bytes, str]] = []
    for upload, role in zip(files, roles, strict=True):
        data = await upload.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise AppError(
                "payload_too_large",
                f"Each photo must be at most {settings.max_upload_mb} MB.",
                status_code=413,
            )
        uploads.append((data, role))

    idempotency_key = metadata.idempotency_key or uuid.uuid4().hex
    payload_hash = _payload_hash(metadata, uploads)
    with database.read_connection(settings) as conn:
        existing = repo.find_job_by_idempotency(conn, user["id"], idempotency_key)
    if existing is not None:
        if existing.get("payload_hash") == payload_hash:
            response.status_code = 200
            return AnalyzeResponse(
                job_id=existing["id"],
                meal_id=existing["meal_id"],
                status=str(existing["status"]),
            )
        raise AppError(
            "idempotency_conflict",
            "This idempotency key was already used with a different payload.",
            status_code=409,
        )

    request.app.state.analyze_limiter.check(user["id"])
    with database.read_connection(settings) as conn:
        _check_cost_caps(settings, conn)
        _check_user_quota(settings, conn, user)
        profile = repo.get_profile(conn, user["id"]) or {}
    tz_name = user.get("timezone") or settings.timezone
    eaten_at, local_date = _eaten_at(metadata, tz_name)
    meal_id = new_id("meal")
    with database.transaction(settings) as conn:
        repo.create_meal(
            conn,
            {
                "id": meal_id,
                "user_id": user["id"],
                "eaten_at": eaten_at,
                "local_date": local_date,
                "meal_category": metadata.meal_category
                or infer_meal_category(eaten_at, tz_name),
                "note": metadata.note,
                "status": "processing",
                "scale_mode": metadata.scale_mode,
                "oil_level": metadata.oil_level
                or profile.get("oil_default")
                or "standard",
                "capture_meta": {"metadata": metadata.model_dump(mode="json")},
            },
        )
    try:
        stored_photos = store_photos(
            settings,
            user_id=user["id"],
            meal_id=meal_id,
            uploads=uploads,
        )
    except Exception:
        _cleanup_meal(settings, meal_id, user["id"])
        raise

    job_id = new_id("job")
    try:
        with database.transaction(settings) as conn:
            for photo in stored_photos:
                repo.insert_meal_photo(
                    conn,
                    {
                        "id": photo["id"],
                        "meal_id": meal_id,
                        "role": photo["role"],
                        "path": photo["path"],
                        "thumb_path": photo["thumb_path"],
                        "width": photo["width"],
                        "height": photo["height"],
                        "captured_at": utc_now_iso(),
                    },
                )
            repo.update_meal(
                conn,
                meal_id,
                user["id"],
                {
                    "photo_paths_json": json_dumps([photo["path"] for photo in stored_photos]),
                    "capture_meta_json": json_dumps(
                        {
                            "metadata": metadata.model_dump(mode="json"),
                            "roles": roles,
                        }
                    ),
                },
            )
            repo.create_job(
                conn,
                {
                    "id": job_id,
                    "meal_id": meal_id,
                    "idempotency_key": idempotency_key,
                    "payload_hash": payload_hash,
                    "status": "queued",
                    "stage": "uploaded",
                },
            )
    except sqlite3.IntegrityError as exc:
        _cleanup_meal(settings, meal_id, user["id"])
        with database.read_connection(settings) as conn:
            existing = repo.find_job_by_idempotency(conn, user["id"], idempotency_key)
        if existing and existing.get("payload_hash") == payload_hash:
            response.status_code = 200
            return AnalyzeResponse(
                job_id=existing["id"],
                meal_id=existing["meal_id"],
                status=str(existing["status"]),
            )
        raise AppError(
            "idempotency_conflict",
            "This idempotency key was already used with a different payload.",
            status_code=409,
        ) from exc
    except Exception:
        _cleanup_meal(settings, meal_id, user["id"])
        raise

    await enqueue_job(settings, job_id)
    response.status_code = 202
    return AnalyzeResponse(job_id=job_id, meal_id=meal_id, status="queued")


def _demo_per100(name: str) -> tuple[dict[str, float], float, str]:
    lowered = name.lower()
    if "dal" in lowered:
        return (
            {
                "energy_kcal": 116.0,
                "protein_g": 5.5,
                "carb_g": 14.0,
                "fat_g": 4.2,
                "fiber_g": 3.5,
                "sugar_g": 1.2,
                "sodium_mg": 250.0,
                "sat_fat_g": 1.0,
                "trans_fat_g": 0.0,
            },
            3.0,
            "included",
        )
    if "rice" in lowered:
        return (
            {
                "energy_kcal": 130.0,
                "protein_g": 2.7,
                "carb_g": 28.0,
                "fat_g": 0.4,
                "fiber_g": 0.6,
                "sugar_g": 0.1,
                "sodium_mg": 2.0,
                "sat_fat_g": 0.1,
                "trans_fat_g": 0.0,
            },
            1.0,
            "included",
        )
    return (
        {
            "energy_kcal": 297.0,
            "protein_g": 8.0,
            "carb_g": 50.0,
            "fat_g": 7.0,
            "fiber_g": 4.0,
            "sugar_g": 1.0,
            "sodium_mg": 300.0,
            "sat_fat_g": 1.0,
            "trans_fat_g": 0.0,
        },
        2.0,
        "included",
    )


def _load_demo_stage1() -> dict[str, Any]:
    path = REPO_ROOT / "packages" / "contracts" / "examples" / "stage1.example.json"
    if path.exists():
        with path.open(encoding="utf-8") as handle:
            return json.load(handle)
    return mock_stage1_payload("Demo fixture", 1)


@router.post("/demo", response_model=MealOut, status_code=201)
def demo(
    request: Request,
    response: Response,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> MealOut:
    del response
    settings: Settings = request.app.state.settings
    if not settings.demo_allowed:
        raise AppError("not_found", "Demo is disabled.", status_code=404)
    stage1 = _load_demo_stage1()
    grounded = []
    for item in stage1.get("items") or []:
        per100, baseline, oil_basis = _demo_per100(str(item.get("canonical_name") or ""))
        grounded.append(
            {
                "temp_id": item.get("temp_id"),
                "query": item.get("canonical_name"),
                "name": item.get("canonical_name"),
                "source": "demo",
                "source_id": f"demo:{normalize_name(str(item.get('canonical_name') or ''))}",
                "source_label": "Demo fixture",
                "per_100g": per100,
                "baseline_oil_g_per_100g": baseline,
                "oil_basis": oil_basis,
                "confidence": max(0.8, float(item.get("confidence") or 0.8)),
                "grams": float(item.get("grams") or 100),
                "grams_range": item.get("grams_range") or [80, 120],
                "grams_source": "vlm",
                "eaten_fraction": float(item.get("eaten_fraction") or 1.0),
                "unit": item.get("unit_hint"),
                "brand": item.get("brand"),
                "preparation": item.get("preparation"),
                "gravy": item.get("gravy"),
                "evidence": "Demo fixture; not a real analysis.",
                "flags": [],
            }
        )
    with database.read_connection(settings) as conn:
        profile = repo.get_profile(conn, user["id"]) or {}
    oil_level = str(profile.get("oil_default") or "standard")
    math_result = compute_meal(
        grounded,
        oil_level=oil_level,
        eating_context=(stage1.get("meal") or {}).get("eating_context", "home"),
        ambiguities=stage1.get("ambiguities") or [],
    )
    for computed, item in zip(math_result["items"], grounded, strict=True):
        computed["name"] = item["name"]
        computed["source"] = "demo"
        computed["source_id"] = item["source_id"]
        computed["source_label"] = "Demo fixture"
        computed["unit"] = item["unit"]
        computed["is_user_corrected"] = False
    meal_id = new_id("meal")
    tz_name = user.get("timezone") or settings.timezone
    eaten_at = datetime.now(ZoneInfo(tz_name)).isoformat(timespec="seconds")
    with database.transaction(settings) as conn:
        repo.create_meal(
            conn,
            {
                "id": meal_id,
                "user_id": user["id"],
                "eaten_at": eaten_at,
                "local_date": local_date_for(eaten_at, tz_name),
                "title": (stage1.get("meal") or {}).get("title") or "Demo meal",
                "meal_category": infer_meal_category(eaten_at, tz_name),
                "note": (stage1.get("meal") or {}).get("note_used"),
                "status": "review",
                "scale_mode": "auto",
                "oil_level": oil_level,
                "capture_meta": {"_demo": True, "roles": []},
            },
        )
        for computed, item in zip(math_result["items"], grounded, strict=True):
            repo.insert_meal_item(
                conn,
                {
                    "id": new_id("mi"),
                    "meal_id": meal_id,
                    "temp_id": item["temp_id"],
                    "name": computed["name"],
                    "brand": item.get("brand"),
                    "grams": computed["grams"],
                    "grams_low": computed["grams_range"][0],
                    "grams_high": computed["grams_range"][1],
                    "unit": item.get("unit"),
                    "per_100g": computed["per_100g"],
                    "source": "demo",
                    "source_id": item["source_id"],
                    "eaten_fraction": computed["eaten_fraction"],
                    "evidence": item["evidence"],
                    "confidence": computed["confidence"],
                    "oil_delta_g": computed["oil_delta_g"],
                    "oil_basis": item["oil_basis"],
                    "cooking_method": item.get("preparation"),
                    "state": "cooked",
                },
            )
        initial = {
            "stage1": stage1,
            "grounding": {"items": grounded, "warnings": []},
            "stage3": math_result,
            "provider": "demo",
            "model": "demo-fixture",
            "fallback_used": False,
            "cost_usd": 0.0,
            "prompt_version": "demo",
            "schema_version": "1.0",
        }
        repo.update_meal(
            conn,
            meal_id,
            user["id"],
            {
                "provider": "demo",
                "model": "demo-fixture",
                "prompt_version": "demo",
                "schema_version": "1.0",
                "cost_usd": 0.0,
                "totals_json": json_dumps(math_result["totals"]),
                "totals_range_json": json_dumps(math_result["totals_range"]),
                "initial_prediction_json": json_dumps(initial),
                "latency_ms": 0,
            },
        )
        meal = repo.get_meal(conn, meal_id, user["id"])
        assert meal is not None
        payload = serialize_meal(conn, meal, settings)
    return MealOut(**payload)


@router.get("", response_model=MealsResponse)
def list_meals(
    request: Request,
    response: Response,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    meal_category: MealCategory | None = Query(default=None),
    user: dict = Depends(require_user),  # noqa: B008
) -> MealsResponse:
    del response
    settings = request.app.state.settings
    with database.read_connection(settings) as conn:
        meals = repo.list_meals(
            conn,
            user["id"],
            limit=limit + 1,
            offset=offset,
            meal_category=meal_category,
        )
        has_more = len(meals) > limit
        summaries = [
            serialize_summary(conn, meal, settings) for meal in meals[:limit]
        ]
    return MealsResponse(meals=summaries, has_more=has_more)


@router.get("/today", response_model=TodayResponse)
def today(
    request: Request,
    response: Response,
    tz: str | None = None,
    user: dict = Depends(require_user),  # noqa: B008
) -> TodayResponse:
    del response
    settings = request.app.state.settings
    tz_name = tz or user.get("timezone") or settings.timezone
    try:
        local_date = datetime.now(ZoneInfo(tz_name)).date().isoformat()
    except Exception as exc:  # noqa: BLE001
        raise AppError("bad_request", "Unknown timezone.", status_code=400) from exc
    with database.read_connection(settings) as conn:
        meals = repo.list_meals_for_date(conn, user["id"], local_date)
        summaries = [serialize_summary(conn, meal, settings) for meal in meals]
    # Only confirmed meals contribute to the day's total. Drafts stay visible
    # so they can be finished, but counting them before the review gate would
    # let an unsaved or partially grounded meal move the budget.
    counted = [
        (summary, meal)
        for summary, meal in zip(summaries, meals, strict=False)
        if summary["status"] == "saved"
    ]
    totals, totals_range = totals_from_meals(
        [summary for summary, _ in counted], [meal for _, meal in counted]
    )
    return TodayResponse(meals=summaries, totals=totals, totals_range=totals_range)


@router.get("/{meal_id}", response_model=MealOut)
def get_meal(
    request: Request,
    response: Response,
    meal_id: str,
    user: dict = Depends(require_user),  # noqa: B008
) -> MealOut:
    del response
    settings = request.app.state.settings
    with database.read_connection(settings) as conn:
        meal = repo.get_meal(conn, meal_id, user["id"])
        if meal is None:
            raise AppError("not_found", "Meal not found.", status_code=404)
        payload = serialize_meal(conn, meal, settings)
    return MealOut(**payload)


def _resolve_food(
    conn: sqlite3.Connection,
    settings: Settings,
    user_id: str,
    food_id: str,
) -> dict[str, Any]:
    personal = repo.get_personal_food(conn, user_id, food_id)
    if personal:
        portion = json_loads(personal.get("portion_json"), {}) or {}
        return {
            "name": personal["display_name"],
            "source": "personal",
            "source_id": personal["id"],
            "per_100g": json_loads(personal.get("per_100g_json"), {}) or {},
            "oil_basis": portion.get("oil_basis", "unknown"),
            "baseline_oil_g_per_100g": portion.get("baseline_oil_g_per_100g", 0.0),
            "confidence": 1.0,
        }
    nutrition = NutritionDB(settings.nutrition_db_path)
    candidate = nutrition.get_recipe(food_id) or nutrition.get_food(food_id)
    if candidate is None and ":" in food_id:
        stripped = food_id.split(":", 1)[1]
        candidate = nutrition.get_recipe(stripped) or nutrition.get_food(stripped)
    if candidate is None:
        raise AppError("not_found", "Food not found.", status_code=404)
    return {
        "name": candidate["name"],
        "source": candidate["source"],
        "source_id": candidate["source_id"] or candidate["id"],
        "per_100g": candidate["per_100g"],
        "oil_basis": candidate.get("oil_basis") or "unknown",
        "baseline_oil_g_per_100g": candidate.get("baseline_oil_g_per_100g") or 0.0,
        "confidence": float(candidate.get("confidence") or 0.8),
    }


def _store_item_from_patch(
    conn: sqlite3.Connection,
    settings: Settings,
    user_id: str,
    meal_id: str,
    patch: Any,
) -> tuple[str, dict[str, Any] | None]:
    if not patch.name or patch.grams is None:
        raise AppError(
            "bad_request", "New items require name and grams.", status_code=400
        )
    item_id = new_id("mi")
    food = (
        _resolve_food(conn, settings, user_id, patch.food_id) if patch.food_id else None
    )
    per_100g = dict(food["per_100g"]) if food else {}
    if food:
        per_100g["_baseline_oil_g_per_100g"] = food.get("baseline_oil_g_per_100g", 0.0)
    grams = float(patch.grams)
    low, high = round(grams * 0.85, 1), round(grams * 1.15, 1)
    repo.insert_meal_item(
        conn,
        {
            "id": item_id,
            "meal_id": meal_id,
            "temp_id": new_id("temp"),
            "name": patch.name,
            "grams": grams,
            "grams_low": low,
            "grams_high": high,
            "per_100g": per_100g,
            "source": food["source"] if food else "none",
            "source_id": food["source_id"] if food else None,
            "helpings": float(patch.helpings or 1.0),
            "eaten_fraction": patch.eaten_fraction if patch.eaten_fraction is not None else 1.0,
            "confidence": food["confidence"] if food else 0.4,
            "oil_delta_g": 0.0,
            "oil_basis": food["oil_basis"] if food else "unknown",
            "is_user_corrected": True,
        },
    )
    if food:
        _remember_food(conn, user_id, food)
    return item_id, food


def _remember_food(
    conn: sqlite3.Connection, user_id: str, food: dict[str, Any]
) -> None:
    if food.get("source") == "personal":
        repo.touch_personal_food(conn, user_id, str(food["source_id"]))
        return
    repo.upsert_personal_food(
        conn,
        user_id,
        display_name=str(food["name"]),
        per_100g=food.get("per_100g") or {},
        portion={
            "baseline_oil_g_per_100g": food.get("baseline_oil_g_per_100g", 0.0),
            "oil_basis": food.get("oil_basis", "unknown"),
        },
        source="user",
        increment_use=True,
    )


@router.patch("/{meal_id}", response_model=MealOut)
def patch_meal(
    request: Request,
    response: Response,
    meal_id: str,
    body: PatchMealRequest,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> MealOut:
    del response
    settings: Settings = request.app.state.settings
    with database.transaction(settings) as conn:
        meal = repo.get_meal(conn, meal_id, user["id"])
        if meal is None:
            raise AppError("not_found", "Meal not found.", status_code=404)
        if meal["status"] == "processing":
            raise AppError(
                "conflict",
                "This meal is still being analyzed. Wait for it to finish before editing.",
                status_code=409,
            )
        initial = json_loads(meal.get("initial_prediction_json"), {}) or {}
        grounding_items = (initial.get("grounding") or {}).get("items") or []
        grounding_map = {
            str(item.get("temp_id")): item
            for item in grounding_items
            if isinstance(item, dict)
        }
        rows = {row["id"]: row for row in repo.list_meal_items(conn, meal_id)}
        overrides: dict[str, str] = {}

        for patch in body.items:
            if patch.remove:
                if patch.id in rows:
                    repo.add_correction(
                        conn,
                        {
                            "id": new_id("cor"),
                            "meal_id": meal_id,
                            "item_id": patch.id,
                            "field": "removed",
                            "old_value": rows[patch.id].get("name"),
                            "new_value": None,
                        },
                    )
                    repo.delete_meal_item(conn, patch.id, meal_id)
                continue
            if patch.id in rows:
                row = rows[patch.id]
                changes: dict[str, Any] = {}
                old_grams = float(row.get("grams") or 0)
                old_helpings = float(row.get("helpings") or 1.0)
                old_low = row.get("grams_low")
                old_high = row.get("grams_high")
                old_low = float(old_low) if old_low is not None else None
                old_high = float(old_high) if old_high is not None else None
                new_helpings = (
                    float(patch.helpings) if patch.helpings is not None else old_helpings
                )
                helpings_changed = abs(new_helpings - old_helpings) > 0.001
                ratio = (
                    new_helpings / old_helpings
                    if old_helpings > 0 and helpings_changed
                    else 1.0
                )
                # Clients may send both grams and helpings (for example an
                # optimistic local preview). Treat a proportional grams change
                # as a helping change so the original uncertainty range scales
                # with it instead of being narrowed to ±10%.
                proportional = False
                if helpings_changed and patch.grams is not None and old_grams > 0:
                    expected = old_grams * ratio
                    proportional = abs(float(patch.grams) - expected) <= max(
                        0.75, expected * 0.01
                    )
                elif helpings_changed and patch.grams is None:
                    proportional = True

                if patch.grams is not None:
                    new_grams = float(patch.grams)
                    changes["grams"] = new_grams
                    if proportional and old_grams > 0:
                        scale = new_grams / old_grams
                        if old_low is not None and old_high is not None:
                            changes["grams_low"] = round(old_low * scale, 1)
                            changes["grams_high"] = round(old_high * scale, 1)
                        else:
                            changes["grams_low"] = round(new_grams * 0.9, 1)
                            changes["grams_high"] = round(new_grams * 1.1, 1)
                    else:
                        changes["grams_low"] = round(new_grams * 0.9, 1)
                        changes["grams_high"] = round(new_grams * 1.1, 1)
                    repo.add_correction(
                        conn,
                        {
                            "id": new_id("cor"),
                            "meal_id": meal_id,
                            "item_id": patch.id,
                            "field": "grams",
                            "old_value": str(row.get("grams")),
                            "new_value": str(patch.grams),
                        },
                    )
                elif helpings_changed and old_helpings > 0:
                    scaled = old_grams * ratio
                    changes["grams"] = round(scaled, 1)
                    if old_low is not None and old_high is not None:
                        changes["grams_low"] = round(old_low * ratio, 1)
                        changes["grams_high"] = round(old_high * ratio, 1)
                    else:
                        changes["grams_low"] = round(scaled * 0.9, 1)
                        changes["grams_high"] = round(scaled * 1.1, 1)

                if helpings_changed:
                    changes["helpings"] = new_helpings
                    repo.add_correction(
                        conn,
                        {
                            "id": new_id("cor"),
                            "meal_id": meal_id,
                            "item_id": patch.id,
                            "field": "helpings",
                            "old_value": str(old_helpings),
                            "new_value": str(new_helpings),
                        },
                    )
                if patch.eaten_fraction is not None:
                    changes["eaten_fraction"] = float(patch.eaten_fraction)
                    repo.add_correction(
                        conn,
                        {
                            "id": new_id("cor"),
                            "meal_id": meal_id,
                            "item_id": patch.id,
                            "field": "eaten_fraction",
                            "old_value": str(row.get("eaten_fraction")),
                            "new_value": str(patch.eaten_fraction),
                        },
                    )
                if patch.oil_level is not None:
                    overrides[patch.id] = patch.oil_level
                if patch.food_id:
                    food = _resolve_food(conn, settings, user["id"], patch.food_id)
                    per_100g = dict(food["per_100g"])
                    per_100g["_baseline_oil_g_per_100g"] = food.get(
                        "baseline_oil_g_per_100g", 0.0
                    )
                    changes.update(
                        {
                            "per_100g_json": json_dumps(per_100g),
                            "source": food["source"],
                            "source_id": food["source_id"],
                            "oil_basis": food["oil_basis"],
                            "confidence": food["confidence"],
                        }
                    )
                    if not patch.name:
                        changes["name"] = food["name"]
                    repo.add_correction(
                        conn,
                        {
                            "id": new_id("cor"),
                            "meal_id": meal_id,
                            "item_id": patch.id,
                            "field": "food_id",
                            "old_value": str(row.get("source_id")),
                            "new_value": str(food["source_id"]),
                        },
                    )
                    _remember_food(conn, user["id"], food)
                if patch.name:
                    changes["name"] = patch.name
                changes["is_user_corrected"] = 1
                repo.update_meal_item(conn, patch.id, meal_id, changes)
            elif patch.name and patch.grams is not None:
                _store_item_from_patch(
                    conn, settings, user["id"], meal_id, patch
                )
                repo.add_correction(
                    conn,
                    {
                        "id": new_id("cor"),
                        "meal_id": meal_id,
                        "item_id": None,
                        "field": "added",
                        "old_value": None,
                        "new_value": patch.name,
                    },
                )
            else:
                raise AppError(
                    "bad_request",
                    "Unknown item id; new items require name and grams.",
                    status_code=400,
                )

        oil_level = body.oil_level or meal.get("oil_level") or "standard"
        eating_context = ((initial.get("stage1") or {}).get("meal") or {}).get(
            "eating_context", "home"
        )
        rows = repo.list_meal_items(conn, meal_id)
        for row in rows:
            per_100g = json_loads(row.get("per_100g_json"), {}) or {}
            source = row.get("source") or "none"
            oil_basis = row.get("oil_basis") or "unknown"
            grounded = grounding_map.get(str(row.get("temp_id")), {})
            gravy = per_100g.get("_gravy") or grounded.get("gravy")
            baseline = float(
                per_100g.get("_baseline_oil_g_per_100g")
                or grounded.get("baseline_oil_g_per_100g")
                or 0.0
            )
            effective = effective_grams(
                float(row.get("grams") or 0), float(row.get("eaten_fraction") or 1.0)
            )
            if source in {"label", "packaged"} or source == "none" or not per_100g:
                oil_delta = 0.0
            else:
                target = oil_target_per_100g(
                    name=str(row.get("name") or ""),
                    gravy=gravy,
                    level=overrides.get(row["id"], oil_level),
                    eating_context=eating_context,
                )
                oil_delta = compute_oil_delta(
                    target_oil_g_per_100g=target,
                    baseline_oil_g_per_100g=baseline,
                    dish_grams=effective,
                    oil_basis=oil_basis,
                    level=overrides.get(row["id"], oil_level),
                    name=str(row.get("name") or ""),
                    gravy=gravy,
                )
            repo.update_meal_item(
                conn, row["id"], meal_id, {"oil_delta_g": round(oil_delta, 3)}
            )

        if body.note is not None:
            repo.update_meal(conn, meal_id, user["id"], {"note": body.note})
        if body.kitchenware_overrides is not None:
            capture = json_loads(meal.get("capture_meta_json"), {}) or {}
            if not isinstance(capture, dict):
                capture = {}
            capture["kitchenware_overrides"] = body.kitchenware_overrides
            repo.update_meal(
                conn,
                meal_id,
                user["id"],
                {"capture_meta_json": json_dumps(capture)},
            )
        if body.oil_level is not None and body.oil_level != meal.get("oil_level"):
            repo.add_correction(
                conn,
                {
                    "id": new_id("cor"),
                    "meal_id": meal_id,
                    "item_id": None,
                    "field": "oil_level",
                    "old_value": str(meal.get("oil_level")),
                    "new_value": body.oil_level,
                },
            )
        meal_updates: dict[str, Any] = {
            "oil_level": oil_level,
            "status": "saved",
        }
        tz_name = user.get("timezone") or settings.timezone
        if body.meal_category is not None:
            current_category = normalize_meal_category(
                meal.get("meal_category"), meal["eaten_at"], tz_name
            )
            if body.meal_category != current_category:
                meal_updates["meal_category"] = body.meal_category
                repo.add_correction(
                    conn,
                    {
                        "id": new_id("cor"),
                        "meal_id": meal_id,
                        "item_id": None,
                        "field": "meal_category",
                        "old_value": current_category,
                        "new_value": body.meal_category,
                    },
                )
        if body.eaten_at:
            try:
                value = parse_datetime(body.eaten_at, tz_name).astimezone(
                    ZoneInfo(tz_name)
                )
            except ValueError as exc:
                raise AppError(
                    "bad_request", "eaten_at must be ISO-8601.", status_code=400
                ) from exc
            meal_updates["eaten_at"] = value.isoformat(timespec="seconds")
            meal_updates["local_date"] = local_date_for(value, tz_name)
        repo.update_meal(conn, meal_id, user["id"], meal_updates)

        rows = repo.list_meal_items(conn, meal_id)
        computed = []
        for row in rows:
            per_100g = json_loads(row.get("per_100g_json"), {}) or {}
            per_100g.pop("_baseline_oil_g_per_100g", None)
            per_100g.pop("_gravy", None)
            low = row.get("grams_low")
            high = row.get("grams_high")
            item = compute_from_stored(
                name=row.get("name") or "",
                per_100g=per_100g or None,
                grams=float(row.get("grams") or 0),
                grams_range=[float(low), float(high)]
                if low is not None and high is not None
                else None,
                eaten_fraction=float(row.get("eaten_fraction") or 1.0),
                oil_delta_g=float(row.get("oil_delta_g") or 0),
                oil_basis=row.get("oil_basis") or "unknown",
                source=row.get("source") or "none",
                grams_source="vlm",
                confidence=float(row.get("confidence") or 0.5),
            )
            computed.append(item)
        totals, totals_range = compute_totals(computed)
        final_items = []
        for row, item in zip(rows, computed, strict=True):
            final_items.append(
                {
                    **item,
                    "id": row["id"],
                    "temp_id": row["temp_id"],
                    "helpings": float(row.get("helpings") or 1.0),
                    "is_user_corrected": True,
                }
            )
        record_final_corrections(
            conn,
            settings,
            meal_id=meal_id,
            user_id=user["id"],
            items=final_items,
            totals=totals,
            totals_range=totals_range,
        )
        meal = repo.get_meal(conn, meal_id, user["id"])
        assert meal is not None
        payload = serialize_meal(conn, meal, settings)
    return MealOut(**payload)


@router.post("/{meal_id}/repeat", response_model=MealOut, status_code=201)
def repeat_meal(
    request: Request,
    response: Response,
    meal_id: str,
    body: RepeatMealRequest | None = None,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> MealOut:
    """Copy a reviewed meal to now (or a chosen time) with the same items.

    The copy is a fresh review draft: photos stay with the original evidence,
    and no provider call or evaluation record is created.
    """

    del response
    settings = request.app.state.settings
    tz_name = user.get("timezone") or settings.timezone
    with database.transaction(settings) as conn:
        source = repo.get_meal(conn, meal_id, user["id"])
        if source is None:
            raise AppError("not_found", "Meal not found.", status_code=404)
        rows = repo.list_meal_items(conn, meal_id)
        if source["status"] in {"processing", "failed"} or not rows:
            raise AppError(
                "bad_request",
                "Only a meal with reviewed items can be logged again.",
                status_code=400,
            )
        if body and body.eaten_at:
            try:
                eaten_at = parse_datetime(body.eaten_at, tz_name).astimezone(
                    ZoneInfo(tz_name)
                )
            except ValueError as exc:
                raise AppError(
                    "bad_request", "eaten_at must be ISO-8601.", status_code=400
                ) from exc
        else:
            eaten_at = datetime.now(ZoneInfo(tz_name))
        new_meal_id = new_id("meal")
        repo.create_meal(
            conn,
            {
                "id": new_meal_id,
                "user_id": user["id"],
                "eaten_at": eaten_at.isoformat(timespec="seconds"),
                "local_date": local_date_for(eaten_at, tz_name),
                "title": source.get("title"),
                "meal_category": (
                    body.meal_category
                    if body and body.meal_category
                    else infer_meal_category(eaten_at, tz_name)
                ),
                "status": "saved" if source["status"] == "saved" else "review",
                "scale_mode": source.get("scale_mode") or "auto",
                "oil_level": source.get("oil_level") or "standard",
                "capture_meta": {"repeat_of": meal_id},
            },
        )
        for row in rows:
            repo.insert_meal_item(
                conn,
                {
                    "id": new_id("mi"),
                    "meal_id": new_meal_id,
                    "temp_id": row["temp_id"],
                    "name": row["name"],
                    "brand": row.get("brand"),
                    "grams": row["grams"],
                    "grams_low": row.get("grams_low"),
                    "grams_high": row.get("grams_high"),
                    "unit": row.get("unit"),
                    "per_100g": json_loads(row.get("per_100g_json"), {}) or {},
                    "source": row.get("source"),
                    "source_id": row.get("source_id"),
                    "helpings": row.get("helpings") or 1.0,
                    "eaten_fraction": row.get("eaten_fraction") or 1.0,
                    "evidence": row.get("evidence"),
                    "confidence": row.get("confidence"),
                    "oil_delta_g": row.get("oil_delta_g") or 0,
                    "oil_basis": row.get("oil_basis") or "unknown",
                    "cooking_method": row.get("cooking_method"),
                    "state": row.get("state"),
                },
            )
        repo.update_meal(
            conn,
            new_meal_id,
            user["id"],
            {
                "totals_json": source.get("totals_json"),
                "totals_range_json": source.get("totals_range_json"),
            },
        )
        copied = repo.get_meal(conn, new_meal_id, user["id"])
        assert copied is not None
        payload = serialize_meal(conn, copied, settings)
    return MealOut(**payload)


@router.delete("/{meal_id}", response_model=None)
def delete_meal(
    request: Request,
    response: Response,
    meal_id: str,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> dict[str, bool]:
    del response
    settings = request.app.state.settings
    with database.transaction(settings) as conn:
        meal = repo.get_meal(conn, meal_id, user["id"])
        if meal is None:
            raise AppError("not_found", "Meal not found.", status_code=404)
        photos = repo.list_meal_photos(conn, meal_id)
        repo.delete_meal_children(conn, meal_id)
        repo.delete_meal_row(conn, meal_id, user["id"])
    delete_photo_files(settings, photos)
    delete_meal_folder(settings, user["id"], meal_id)
    delete_eval_raw(settings, meal_id)
    return {"deleted": True}


@router.post("/{meal_id}/reanalyze", response_model=AnalyzeResponse, status_code=202)
async def reanalyze(
    request: Request,
    response: Response,
    meal_id: str,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> AnalyzeResponse:
    del response
    settings: Settings = request.app.state.settings
    request.app.state.analyze_limiter.check(user["id"])
    job_id = new_id("job")
    with database.transaction(settings) as conn:
        meal = repo.get_meal(conn, meal_id, user["id"])
        if meal is None:
            raise AppError("not_found", "Meal not found.", status_code=404)
        if not repo.list_meal_photos(conn, meal_id):
            raise AppError("bad_request", "This meal has no photos to reanalyze.", status_code=400)
        if meal["status"] == "processing":
            raise AppError(
                "conflict",
                "This meal is already being analyzed.",
                status_code=409,
            )
        active = conn.execute(
            "SELECT 1 FROM jobs WHERE meal_id = ? AND status IN ('queued', 'processing')",
            (meal_id,),
        ).fetchone()
        if active is not None:
            raise AppError(
                "conflict",
                "This meal already has an analysis in progress.",
                status_code=409,
            )
        if meal["status"] == "saved":
            raise AppError(
                "conflict",
                "Saved meals cannot be reanalyzed; start a new capture instead.",
                status_code=409,
            )
        _check_cost_caps(settings, conn)
        repo.update_meal(conn, meal_id, user["id"], {"status": "processing"})
        repo.create_job(
            conn,
            {
                "id": job_id,
                "meal_id": meal_id,
                "idempotency_key": new_id("reanalyze"),
                "payload_hash": None,
                "status": "queued",
                "stage": "uploaded",
            },
        )
    await enqueue_job(settings, job_id)
    return AnalyzeResponse(job_id=job_id, meal_id=meal_id, status="queued")
