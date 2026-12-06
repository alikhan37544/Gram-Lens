"""Profile and kitchenware routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.auth import require_csrf, require_user
from app.db import database, repo
from app.errors import AppError
from app.models import (
    KitchenwareItem,
    KitchenwarePutRequest,
    KitchenwareResponse,
    ProfileOut,
    ProfilePatch,
)

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _profile_out(profile: dict) -> ProfileOut:
    return ProfileOut(
        goals=profile.get("goals") or {},
        units=profile.get("units") or "metric",
        oil_default=profile.get("oil_default") or "standard",
        dietary=profile.get("dietary") or {},
        privacy=profile.get("privacy") or {},
        hide_calories=bool(profile.get("hide_calories")),
        updated_at=profile.get("updated_at"),
    )


@router.get("", response_model=ProfileOut)
def get_profile(
    request: Request,
    response: Response,
    user: dict = Depends(require_user),  # noqa: B008
) -> ProfileOut:
    del response
    settings = request.app.state.settings
    with database.transaction(settings) as conn:
        profile = repo.ensure_profile(conn, user["id"])
    return _profile_out(repo.profile_to_dict(profile) or {})


@router.patch("", response_model=ProfileOut)
def patch_profile(
    request: Request,
    response: Response,
    body: ProfilePatch,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> ProfileOut:
    del response
    settings = request.app.state.settings
    with database.transaction(settings) as conn:
        repo.ensure_profile(conn, user["id"])
        repo.update_profile(
            conn, user["id"], body.model_dump(exclude_unset=True, exclude_none=True)
        )
        profile = repo.get_profile(conn, user["id"])
    return _profile_out(repo.profile_to_dict(profile) or {})


def _kitchenware_response(items: list[dict]) -> KitchenwareResponse:
    def default_id(type_name: str) -> str | None:
        for item in items:
            if item["type"] == type_name and item.get("is_default"):
                return item["id"]
        for item in items:
            if item["type"] == type_name:
                return item["id"]
        return None

    version = max((int(item.get("version") or 1) for item in items), default=1)
    return KitchenwareResponse(
        version=version,
        items=[
            KitchenwareItem(
                **{key: item.get(key) for key in KitchenwareItem.model_fields}
            )
            for item in items
        ],
        defaults={
            "plate_id": default_id("plate"),
            "katori_id": next(
                (
                    item["id"]
                    for item in items
                    if item["type"] == "katori" or "katori" in item["id"]
                ),
                default_id("bowl"),
            ),
            "bowl_id": next(
                (
                    item["id"]
                    for item in items
                    if item["type"] == "bowl" and "katori" not in item["id"]
                ),
                None,
            ),
            "glass_id": default_id("glass"),
            "default_fill_fraction": 0.8,
            "tbsp_ml": 15,
            "tsp_ml": 5,
        },
    )


@router.get("/kitchenware", response_model=KitchenwareResponse)
def get_kitchenware(
    request: Request,
    response: Response,
    user: dict = Depends(require_user),  # noqa: B008
) -> KitchenwareResponse:
    del response
    settings = request.app.state.settings
    with database.transaction(settings) as conn:
        repo.ensure_kitchenware_defaults(conn, user["id"])
        items = repo.list_kitchenware(conn, user["id"])
    return _kitchenware_response(items)


@router.put("/kitchenware", response_model=KitchenwareResponse)
def put_kitchenware(
    request: Request,
    response: Response,
    body: KitchenwarePutRequest,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> KitchenwareResponse:
    del response
    settings = request.app.state.settings
    if not body.items:
        raise AppError("bad_request", "At least one kitchenware item is required.", status_code=400)
    payload = [item.model_dump() for item in body.items]
    with database.transaction(settings) as conn:
        items = repo.replace_kitchenware(conn, user["id"], payload)
    return _kitchenware_response(items)
