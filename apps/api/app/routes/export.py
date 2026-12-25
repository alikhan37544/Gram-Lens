"""Data export and account deletion."""

from __future__ import annotations

import csv
import io
import json
import shutil
import zipfile
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.auth import (
    clear_session_cookie,
    require_csrf,
    require_user,
    verify_password,
)
from app.db import database, repo
from app.errors import AppError
from app.image_utils import delete_meal_folder, resolve_photo_path
from app.models import DeletedResponse, DeleteMeRequest
from app.stages.stage4_eval import delete_eval_raw
from app.utils import json_loads, utc_now_iso

router = APIRouter(prefix="/api", tags=["export"])


def _csv_bytes(meals: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "meal_id",
            "eaten_at",
            "local_date",
            "title",
            "meal_category",
            "status",
            "kcal",
            "protein_g",
            "carb_g",
            "fat_g",
            "fiber_g",
            "sodium_mg",
        ]
    )
    for meal in meals:
        totals = json_loads(meal.get("totals_json"), {}) or {}
        writer.writerow(
            [
                meal["id"],
                meal["eaten_at"],
                meal["local_date"],
                meal.get("title") or "",
                meal.get("meal_category") or "",
                meal.get("status") or "",
                totals.get("kcal", 0),
                totals.get("protein_g", 0),
                totals.get("carb_g", 0),
                totals.get("fat_g", 0),
                totals.get("fiber_g", 0),
                totals.get("sodium_mg", 0),
            ]
        )
    return buffer.getvalue()


def _export_payload(
    settings: Any, user: dict[str, Any], include_photo_paths: bool
) -> dict[str, Any]:
    with database.read_connection(settings) as conn:
        rows = repo.export_rows(conn, user["id"])
    meals = [meal for meal in rows["meals"] if not meal.get("deleted_at")]
    meal_ids = {meal["id"] for meal in meals}
    items_by_meal: dict[str, list[dict[str, Any]]] = {}
    for item in rows["items"]:
        if item["meal_id"] not in meal_ids:
            continue
        item = dict(item)
        item["per_100g"] = json_loads(item.pop("per_100g_json", None), {})
        item["photo_ids"] = json_loads(item.pop("photo_ids_json", None), [])
        items_by_meal.setdefault(item["meal_id"], []).append(item)
    photos_by_meal: dict[str, list[dict[str, Any]]] = {}
    for photo in rows["photos"]:
        if photo["meal_id"] not in meal_ids:
            continue
        data = {
            key: photo.get(key)
            for key in ("id", "meal_id", "role", "width", "height", "captured_at")
        }
        if include_photo_paths:
            data["path"] = photo.get("path")
        photos_by_meal.setdefault(photo["meal_id"], []).append(data)
    corrections_by_meal: dict[str, list[dict[str, Any]]] = {}
    for correction in rows["corrections"]:
        if correction["meal_id"] not in meal_ids:
            continue
        corrections_by_meal.setdefault(correction["meal_id"], []).append(correction)

    exported_meals: list[dict[str, Any]] = []
    for meal in meals:
        data = dict(meal)
        data.pop("user_id", None)
        data.pop("initial_prediction_json", None)
        data["items"] = items_by_meal.get(meal["id"], [])
        data["photos"] = photos_by_meal.get(meal["id"], [])
        data["corrections"] = corrections_by_meal.get(meal["id"], [])
        data["totals"] = json_loads(meal.get("totals_json"), {})
        data.pop("totals_json", None)
        data["totals_range"] = json_loads(meal.get("totals_range_json"), {})
        data.pop("totals_range_json", None)
        exported_meals.append(data)

    personal_foods = []
    for food in rows["personal_foods"]:
        food = dict(food)
        food["per_100g"] = json_loads(food.pop("per_100g_json", None), {})
        food["portion"] = json_loads(food.pop("portion_json", None), {})
        personal_foods.append(food)

    manifest = {
        "app": "GramLens",
        "format_version": 1,
        "generated_at": utc_now_iso(),
        "user": {
            "id": user.get("id"),
            "email": user.get("email"),
            "timezone": user.get("timezone"),
        },
        "counts": {
            "meals": len(exported_meals),
            "items": sum(len(value) for value in items_by_meal.values()),
            "photos": sum(len(value) for value in photos_by_meal.values()),
            "personal_foods": len(personal_foods),
        },
        "photos_included": include_photo_paths,
    }
    return {
        "manifest": manifest,
        "profile": repo.profile_to_dict(rows["profile"]),
        "kitchenware": rows["kitchenware"],
        "meals": exported_meals,
        "personal_foods": personal_foods,
        "meals_csv": _csv_bytes(meals),
    }


@router.get("/export")
def export_data(
    request: Request,
    response: Response,
    photos: int = Query(default=0, ge=0, le=1),
    user: dict = Depends(require_user),  # noqa: B008
) -> Response:
    del response
    settings = request.app.state.settings
    payload = _export_payload(settings, user, include_photo_paths=bool(photos))
    if not photos:
        return JSONResponse(payload)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "manifest.json", json.dumps(payload, ensure_ascii=False, indent=2)
        )
        archive.writestr("meals.csv", payload["meals_csv"])
        with database.read_connection(settings) as conn:
            meal_rows = [
                meal for meal in repo.export_rows(conn, user["id"])["meals"]
                if not meal.get("deleted_at")
            ]
            for meal in meal_rows:
                for photo in repo.list_meal_photos(conn, meal["id"]):
                    try:
                        path = resolve_photo_path(settings, str(photo["path"]))
                    except AppError:
                        continue
                    if path.exists():
                        archive.write(
                            path, arcname=f"photos/{meal['id']}/{path.name}"
                        )
    headers = {"Content-Disposition": 'attachment; filename="gramlens-export.zip"'}
    return Response(buffer.getvalue(), media_type="application/zip", headers=headers)


@router.delete("/me", response_model=DeletedResponse)
def delete_account(
    request: Request,
    response: Response,
    body: DeleteMeRequest,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> DeletedResponse:
    settings = request.app.state.settings
    if not verify_password(str(user["password_hash"]), body.password):
        raise AppError("forbidden", "Incorrect password.", status_code=403)
    with database.read_connection(settings) as conn:
        meals = repo.list_all_meals(conn, user["id"])
    for meal in meals:
        delete_meal_folder(settings, user["id"], meal["id"])
        delete_eval_raw(settings, meal["id"])
    user_photo_dir = (settings.photo_storage_dir / user["id"]).resolve()
    root = settings.photo_storage_dir.resolve()
    if user_photo_dir.is_dir() and root in user_photo_dir.parents:
        shutil.rmtree(user_photo_dir, ignore_errors=True)
    with database.transaction(settings) as conn:
        database.set_meta(conn, "owner_deleted", "1")
        repo.delete_user(conn, user["id"])
    clear_session_cookie(response, settings)
    return DeletedResponse(deleted=True)
