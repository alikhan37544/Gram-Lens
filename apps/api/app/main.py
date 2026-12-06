"""FastAPI app factory, startup seeding, request IDs, routers."""

from __future__ import annotations

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.auth import RateLimiter, password_hash_from_settings, verify_password
from app.config import Settings, get_settings
from app.db import database, repo
from app.errors import install_exception_handlers
from app.jobs import recover_stale_jobs
from app.logging_utils import configure_logging
from app.routes import auth, export, foods, health, jobs, meals, photos, profile

logger = logging.getLogger("gramlens.main")


def seed_owner(settings: Settings) -> None:
    """Create/update the single local user plus profile and kitchenware presets."""

    password_hash = password_hash_from_settings(settings)
    with database.transaction(settings) as conn:
        if database.get_meta(conn, "owner_deleted") == "1":
            return
        user = repo.first_user(conn)
        if user is None:
            user = repo.create_user(
                conn,
                user_id="user_local",
                email=None,
                password_hash=password_hash,
                timezone=settings.timezone,
            )
        elif (
            not settings.is_production
            and settings.app_password is not None
            and not verify_password(
                str(user["password_hash"]), settings.app_password.get_secret_value()
            )
        ):
            repo.update_user_password(conn, user["id"], password_hash)
        repo.ensure_profile(conn, user["id"])
        repo.ensure_kitchenware_defaults(conn, user["id"])


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    database.init_db(settings)
    seed_owner(settings)
    try:
        recover_stale_jobs(settings)
    except Exception:  # noqa: BLE001 - startup should surface DB errors later
        logger.exception("stale job recovery failed")
    logger.info("GramLens API ready env=%s provider=%s", settings.app_env, settings.vlm_provider)
    yield


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.login_limiter = RateLimiter(limit=5, window_seconds=60)
    app.state.analyze_limiter = RateLimiter(
        limit=settings.analyze_rate_limit_per_hour, window_seconds=3600
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app_base_url],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    install_exception_handlers(app)
    for module in (auth, jobs, meals, foods, profile, export, health, photos):
        app.include_router(module.router)
    return app


app = create_app()
