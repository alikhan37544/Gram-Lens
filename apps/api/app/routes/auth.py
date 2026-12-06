"""Auth routes."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.auth import (
    clear_session_cookie,
    client_key,
    csrf_token_for_request,
    decode_session,
    issue_csrf,
    new_session_payload,
    require_user,
    set_csrf_cookie,
    set_session_cookie,
    user_public,
    verify_csrf,
    verify_password,
)
from app.db import database, repo
from app.errors import AppError
from app.models import AuthMeResponse, LoginRequest, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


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
    with database.transaction(settings) as conn:
        repo.ensure_profile(conn, user["id"])
        repo.ensure_kitchenware_defaults(conn, user["id"])
    csrf_token = request.headers.get("X-CSRF-Token") or ""
    payload = new_session_payload(user["id"], csrf_token)
    set_session_cookie(response, settings, payload)
    set_csrf_cookie(response, settings, csrf_token)
    return {"user": UserOut(**user_public(user))}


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


@router.get("/me", response_model=AuthMeResponse)
def me(request: Request, response: Response) -> AuthMeResponse:
    user = require_user(request, response)
    token = csrf_token_for_request(request)
    if not token:
        token = issue_csrf(response, request.app.state.settings)
    return AuthMeResponse(user=UserOut(**user_public(user)), csrf_token=token)
