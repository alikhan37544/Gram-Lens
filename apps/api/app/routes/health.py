"""Health endpoints (public minimal, admin detailed)."""

from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, Request, Response

from app.auth import require_user
from app.db import database
from app.db.ddl import APP_SCHEMA_VERSION
from app.db.nutrition import NutritionDB
from app.models import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get("/admin/health")
def admin_health(
    request: Request,
    response: Response,
    user: dict = Depends(require_user),  # noqa: B008
) -> dict:
    del response, user
    settings = request.app.state.settings
    database_ok = True
    database_error = None
    version = None
    try:
        with database.read_connection(settings) as conn:
            conn.execute("SELECT 1").fetchone()
            version = database.schema_version_conn(conn)
    except Exception as exc:  # noqa: BLE001
        database_ok = False
        database_error = type(exc).__name__
    try:
        usage = shutil.disk_usage(settings.data_dir)
        disk = {
            "free_mb": round(usage.free / 1024 / 1024, 1),
            "total_mb": round(usage.total / 1024 / 1024, 1),
        }
    except OSError:
        disk = {"free_mb": None, "total_mb": None}
    nutrition = NutritionDB(settings.nutrition_db_path)
    return {
        "app": settings.app_name,
        "status": "ok" if database_ok else "degraded",
        "database": {
            "ok": database_ok,
            "error": database_error,
            "schema_version": version,
            "expected_schema_version": APP_SCHEMA_VERSION,
        },
        "nutrition_db": nutrition.status(),
        "disk": disk,
        "provider": settings.redacted_provider_config(),
        "jobs_inline": settings.run_jobs_inline,
    }
