"""Auth routes: password fallback, Google OAuth, session introspection."""

from __future__ import annotations

import secrets
import time

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from app.auth import (
    DEVICE_CODE_TTL_SECONDS,
    DEVICE_POLL_INTERVAL_SECONDS,
    begin_google_login,
    clear_oauth_state_cookie,
    clear_session_cookie,
    client_key,
    csrf_token_for_request,
    decode_session,
    exchange_google_identity,
    hash_device_code,
    issue_csrf,
    issue_session_token,
    login_with_google,
    new_device_credentials,
    new_session_payload,
    normalize_user_code,
    require_csrf,
    require_user,
    set_csrf_cookie,
    set_oauth_state_cookie,
    set_session_cookie,
    user_public,
    verify_csrf,
    verify_oauth_state,
    verify_password,
)
from app.config import Settings
from app.db import database, repo
from app.errors import AppError
from app.models import (
    AuthConfigOut,
    AuthMeResponse,
    DeviceApproveRequest,
    DevicePollRequest,
    DevicePollResponse,
    DeviceStartResponse,
    LoginRequest,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _login_redirect(settings: Settings, error: str | None = None) -> RedirectResponse:
    target = f"{settings.app_base_url.rstrip('/')}/login"
    if error:
        target = f"{target}?error={error}"
    return RedirectResponse(target, status_code=303)


@router.get("/config", response_model=AuthConfigOut)
def auth_config(request: Request) -> AuthConfigOut:
    settings = request.app.state.settings
    return AuthConfigOut(
        google_enabled=settings.google_enabled,
        password_enabled=settings.password_login_enabled,
        signup_open=bool(settings.google_allow_signup),
    )


@router.get("/csrf")
def csrf(request: Request, response: Response) -> dict[str, str]:
    settings = request.app.state.settings
    token = ""
    if settings.session_secret is not None:
        cookie = request.cookies.get(settings.session_cookie_name)
        if cookie:
            payload = decode_session(cookie, settings.session_secret.get_secret_value())
            if payload:
                token = str(payload.get("csrf") or "")
    if not token:
        token = issue_csrf(response, settings)
    else:
        set_csrf_cookie(response, settings, token)
    return {"csrf_token": token}


@router.post("/login")
def login(
    request: Request, response: Response, body: LoginRequest
) -> dict[str, UserOut]:
    settings = request.app.state.settings
    if not settings.password_login_enabled:
        raise AppError(
            "bad_request", "Password sign-in is disabled; use Google sign-in.", status_code=400
        )
    request.app.state.login_limiter.check(client_key(request))
    verify_csrf(request, require_session=False)
    with database.read_connection(settings) as conn:
        user = repo.first_user(conn)
    if user is None:
        raise AppError("unauthorized", "No local user exists.", status_code=401)
    # Argon2 is deliberately verified outside the write transaction: a wrong
    # password must not hold SQLite's single writer lock while hashing.
    if not verify_password(str(user["password_hash"]), body.password):
        raise AppError("unauthorized", "Incorrect password.", status_code=401)
    if user.get("status") != "active":
        raise AppError("forbidden", "This account has been disabled.", status_code=403)
    with database.transaction(settings) as conn:
        repo.ensure_profile(conn, user["id"])
        repo.ensure_kitchenware_defaults(conn, user["id"])
        repo.touch_user_login(conn, user["id"])
    csrf_token = request.headers.get("X-CSRF-Token") or ""
    payload = new_session_payload(user["id"], csrf_token)
    set_session_cookie(response, settings, payload)
    set_csrf_cookie(response, settings, csrf_token)
    return {"user": UserOut(**user_public(user))}


@router.get("/google/start")
def google_start(request: Request) -> RedirectResponse:
    settings = request.app.state.settings
    if not settings.google_enabled:
        raise AppError(
            "bad_request", "Google sign-in is not configured on this server.", status_code=400
        )
    request.app.state.login_limiter.check(client_key(request))
    url, state = begin_google_login(settings)
    redirect = RedirectResponse(url, status_code=302)
    set_oauth_state_cookie(redirect, settings, state)
    return redirect


@router.get("/google/callback")
async def google_callback(request: Request) -> RedirectResponse:
    settings = request.app.state.settings
    if not settings.google_enabled:
        raise AppError(
            "bad_request", "Google sign-in is not configured on this server.", status_code=400
        )
    if request.query_params.get("error"):
        redirect = _login_redirect(settings, error="google_cancelled")
        clear_oauth_state_cookie(redirect, settings)
        return redirect
    code = request.query_params.get("code") or ""
    if not code:
        raise AppError("bad_request", "Google did not return a code.", status_code=400)
    verify_oauth_state(request)

    identity = await exchange_google_identity(settings, code)
    user = login_with_google(settings, identity)

    csrf_token = secrets.token_urlsafe(32)
    redirect = _login_redirect(settings)
    set_session_cookie(redirect, settings, new_session_payload(user["id"], csrf_token))
    set_csrf_cookie(redirect, settings, csrf_token)
    clear_oauth_state_cookie(redirect, settings)
    return redirect


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    settings = request.app.state.settings
    verify_csrf(request, require_session=False)
    token = request.cookies.get(settings.session_cookie_name)
    if token and settings.session_secret is not None:
        payload = decode_session(
            token, settings.session_secret.get_secret_value()
        )
        jti = payload.get("jti") if payload else None
        if jti:
            with database.transaction(settings) as conn:
                repo.revoke_session(conn, str(jti), int(payload["exp"]))
    clear_session_cookie(response, settings)
    return {"ok": True}


@router.post("/device/start", response_model=DeviceStartResponse)
def device_start(request: Request) -> DeviceStartResponse:
    """Mint a device code for the Android app (ADR-023).

    The app opens `verification_url` in a browser. The user signs in there
    (Google or owner password) and approves the short code; the app polls
    `POST /api/auth/device/poll` for its session.
    """

    settings = request.app.state.settings
    if not (settings.google_enabled or settings.password_login_enabled):
        raise AppError(
            "bad_request", "No sign-in method is configured on this server.", status_code=400
        )
    request.app.state.login_limiter.check(client_key(request))
    device_code, user_code = new_device_credentials()
    now = int(time.time())
    with database.transaction(settings) as conn:
        repo.purge_expired_device_codes(conn, now)
        repo.create_device_code(
            conn,
            device_code_hash=hash_device_code(device_code),
            user_code=user_code,
            expires_at=now + DEVICE_CODE_TTL_SECONDS,
        )
    return DeviceStartResponse(
        device_code=device_code,
        user_code=user_code,
        verification_url=(
            f"{settings.app_base_url.rstrip('/')}/link?code={user_code}"
        ),
        expires_in=DEVICE_CODE_TTL_SECONDS,
        interval=DEVICE_POLL_INTERVAL_SECONDS,
    )


@router.post("/device/approve")
def device_approve(
    request: Request,
    response: Response,
    body: DeviceApproveRequest,
    user: dict = Depends(require_user),  # noqa: B008
    _csrf: None = Depends(require_csrf),  # noqa: B008
) -> dict[str, object]:
    """Called by the `/link` page while the user is signed in there."""

    del response
    settings = request.app.state.settings
    user_code = normalize_user_code(body.user_code)
    if not user_code:
        raise AppError(
            "bad_request", "That code is not the 8 characters shown on the app.", status_code=400
        )
    now = int(time.time())
    with database.transaction(settings) as conn:
        row = repo.get_device_code_by_user_code(conn, user_code)
        if row is None:
            raise AppError(
                "not_found", "That code was not found. Start again on the app.", status_code=404
            )
        if int(row["expires_at"]) < now:
            repo.delete_device_code(conn, str(row["device_code_hash"]))
            raise AppError(
                "expired", "That code expired. Start again on the app.", status_code=410
            )
        if row["status"] == "approved":
            raise AppError(
                "conflict", "That code was already used.", status_code=409
            )
        changed = repo.approve_device_code(conn, user_code, user["id"])
    if not changed:
        raise AppError("conflict", "That code was already used.", status_code=409)
    return {"ok": True, "user_code": user_code}


@router.post("/device/poll", response_model=DevicePollResponse)
def device_poll(
    request: Request,
    body: DevicePollRequest,
) -> DevicePollResponse:
    settings = request.app.state.settings
    request.app.state.device_limiter.check(client_key(request))
    device_hash = hash_device_code(body.device_code)
    now = int(time.time())
    with database.transaction(settings) as conn:
        row = repo.get_device_code_by_hash(conn, device_hash)
        if row is None:
            return DevicePollResponse(status="expired")
        if int(row["expires_at"]) < now:
            repo.delete_device_code(conn, device_hash)
            return DevicePollResponse(status="expired")
        if row["status"] != "approved" or not row.get("user_id"):
            return DevicePollResponse(status="pending")
        user = repo.get_user(conn, str(row["user_id"]))
        if user is None or user.get("status") != "active":
            repo.delete_device_code(conn, device_hash)
            raise AppError(
                "forbidden", "This account has been disabled.", status_code=403
            )
        token, csrf = issue_session_token(settings, user["id"])
        repo.delete_device_code(conn, device_hash)
        repo.touch_user_login(conn, user["id"])
    return DevicePollResponse(
        status="approved",
        session_token=token,
        csrf_token=csrf,
        user=UserOut(**user_public(user)),
    )


@router.get("/me", response_model=AuthMeResponse)
def me(request: Request, response: Response) -> AuthMeResponse:
    user = require_user(request, response)
    token = csrf_token_for_request(request)
    if not token:
        token = issue_csrf(response, request.app.state.settings)
    return AuthMeResponse(user=UserOut(**user_public(user)), csrf_token=token)
