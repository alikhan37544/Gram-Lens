"""Authenticated photo streaming. Never expose a static directory."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import FileResponse

from app.auth import require_user
from app.db import database, repo
from app.errors import AppError
from app.image_utils import resolve_photo_path

router = APIRouter(prefix="/api/photos", tags=["photos"])


@router.get("/{photo_id}")
def photo(
    request: Request,
    response: Response,
    photo_id: str,
    thumb: int = 0,
    user: dict = Depends(require_user),  # noqa: B008
) -> FileResponse:
    del response
    settings = request.app.state.settings
    with database.read_connection(settings) as conn:
        row = repo.get_photo_for_user(conn, photo_id, user["id"])
    if row is None:
        raise AppError("not_found", "Photo not found.", status_code=404)
    path = row.get("thumb_path") if thumb and row.get("thumb_path") else row.get("path")
    if not path:
        raise AppError("not_found", "Photo not found.", status_code=404)
    resolved = resolve_photo_path(settings, str(path))
    if not resolved.exists():
        raise AppError("not_found", "Photo file is missing.", status_code=404)
    return FileResponse(
        resolved,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=86400"},
    )
