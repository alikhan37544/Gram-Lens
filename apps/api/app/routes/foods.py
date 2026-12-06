"""Food search and personal foods."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response

from app.auth import require_csrf, require_user
from app.db import database, repo
from app.db.nutrition import NutritionDB, source_label
from app.models import (
    FoodSearchItem,
    FoodSearchResponse,
    Macros,
    PersonalFoodCreate,
    PersonalFoodOut,
)
from app.utils import json_loads

router = APIRouter(prefix="/api/foods", tags=["foods"])


def _personal_item(row: dict) -> FoodSearchItem:
    portion = json_loads(row.get("portion_json"), {}) or {}
    return FoodSearchItem(
        id=row["id"],
        name=row["display_name"],
        kind="food",
        source="personal",
        source_label=source_label("personal"),
        per_100g=Macros(**(json_loads(row.get("per_100g_json"), {}) or {})),
        serving_grams=(portion or {}).get("serving_grams"),
        density_g_ml=(portion or {}).get("density_g_ml"),
        baseline_oil_g_per_100g=(portion or {}).get("baseline_oil_g_per_100g"),
        oil_basis=(portion or {}).get("oil_basis", "unknown"),
        confidence=1.0,
    )


@router.get("/search", response_model=FoodSearchResponse)
def search(
    request: Request,
    response: Response,
    q: str = Query(min_length=1, max_length=120),
    user: dict = Depends(require_user),  # noqa: B008
) -> FoodSearchResponse:
    del response
    settings = request.app.state.settings
    items: list[FoodSearchItem] = []
    with database.read_connection(settings) as conn:
        personal = repo.search_personal_foods(conn, user["id"], q, limit=10)
    for row in personal:
        items.append(_personal_item(row))
    nutrition = NutritionDB(settings.nutrition_db_path)
    for candidate in nutrition.search_all(q, limit=10):
        items.append(
            FoodSearchItem(
                id=candidate["id"],
                name=candidate["name"],
                kind=candidate["kind"],
                source=candidate["source"],
                source_label=candidate["source_label"],
                per_100g=Macros(**(candidate.get("per_100g") or {})),
                serving_grams=candidate.get("serving_grams"),
                density_g_ml=candidate.get("density_g_ml"),
                baseline_oil_g_per_100g=candidate.get("baseline_oil_g_per_100g"),
                oil_basis=candidate.get("oil_basis") or "unknown",
                confidence=candidate.get("confidence"),
            )
        )
    seen: set[str] = set()
    unique: list[FoodSearchItem] = []
    for item in items:
        if item.id in seen:
            continue
        seen.add(item.id)
        unique.append(item)
    return FoodSearchResponse(items=unique[:10])


@router.post("/personal", status_code=201, response_model=PersonalFoodOut)
def create_personal(
    request: Request,
    response: Response,
    body: PersonalFoodCreate,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> PersonalFoodOut:
    del response
    settings = request.app.state.settings
    with database.transaction(settings) as conn:
        row = repo.upsert_personal_food(
            conn,
            user["id"],
            display_name=body.name,
            brand=body.brand,
            per_100g=body.per_100g.model_dump(),
            portion=body.portion,
            source="user",
            increment_use=False,
        )
    portion = json_loads(row.get("portion_json"), {}) or {}
    return PersonalFoodOut(
        id=row["id"],
        name=row["display_name"],
        brand=row.get("brand"),
        source=row["source"],
        per_100g=Macros(**(json_loads(row.get("per_100g_json"), {}) or {})),
        portion=portion or None,
        use_count=int(row.get("use_count") or 0),
    )
