"""Single-user auth: Argon2id passwords, signed sessions, CSRF, rate limits."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Request, Response

from app.config import Settings
from app.db import repo
from app.db.database import read_connection
from app.errors import AppError

SESSION_IDLE_SECONDS = 7 * 24 * 3600
SESSION_ABSOLUTE_SECONDS = 30 * 24 * 3600
SESSION_REFRESH_SECONDS = 3600
CSRF_COOKIE_NAME = "gramlens_csrf"
CSRF_MAX_AGE = SESSION_ABSOLUTE_SECONDS

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or not password:
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_hash_from_settings(settings: Settings) -> str:
    """Return the configured Argon2 hash, hashing dev APP_PASSWORD if needed."""

    if settings.app_password_hash is not None:
        value = settings.app_password_hash.get_secret_value().strip()
        if value:
            return value
    if settings.is_production:
        raise RuntimeError("APP_PASSWORD_HASH is required in production")
    if settings.app_password is None:
        raise RuntimeError("APP_PASSWORD is required in development")
    return hash_password(settings.app_password.get_secret_value())


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def _sign(value: str, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), value.encode("ascii"), hashlib.sha256).digest()
    return _b64encode(digest)


def encode_session(payload: dict[str, Any], secret: str) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    body = _b64encode(raw)
    return f"{body}.{_sign(body, secret)}"


def decode_session(token: str, secret: str, *, now: int | None = None) -> dict[str, Any] | None:
    try:
        body, signature = token.split(".", 1)
    except ValueError:
        return None
    expected = _sign(body, secret)
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_b64decode(body))
    except (ValueError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    current = int(time.time()) if now is None else now
    try:
        created = int(payload["created"])
        last = int(payload["last"])
        expires = int(payload["exp"])
        payload["uid"]
        payload["csrf"]
    except (KeyError, TypeError, ValueError):
        return None
    if current >= expires:
        return None
    if current - last > SESSION_IDLE_SECONDS:
        return None
    if current - created > SESSION_ABSOLUTE_SECONDS:
        return None
    return payload


def new_session_payload(user_id: str, csrf_token: str, *, now: int | None = None) -> dict[str, Any]:
    current = int(time.time()) if now is None else now
    return {
        "uid": user_id,
        "jti": secrets.token_urlsafe(16),
        "created": current,
        "last": current,
        "exp": current + SESSION_ABSOLUTE_SECONDS,
        "csrf": csrf_token,
    }


def refresh_session_payload(payload: dict[str, Any], *, now: int | None = None) -> dict[str, Any]:
    current = int(time.time()) if now is None else now
    refreshed = dict(payload)
    refreshed["last"] = current
    refreshed["exp"] = min(int(payload["exp"]), int(payload["created"]) + SESSION_ABSOLUTE_SECONDS)
    return refreshed


def _cookie_kwargs(settings: Settings) -> dict[str, Any]:
    return {
        "httponly": True,
        "secure": settings.is_production,
        "samesite": "lax",
        "path": "/",
    }


def set_session_cookie(
    response: Response, settings: Settings, payload: dict[str, Any]
) -> None:
    secret = settings.session_secret.get_secret_value() if settings.session_secret else ""
    response.set_cookie(
        key=settings.session_cookie_name,
        value=encode_session(payload, secret),
        max_age=SESSION_ABSOLUTE_SECONDS,
        **_cookie_kwargs(settings),
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.is_production,
        samesite="lax",
        httponly=True,
    )


def set_csrf_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=token,
        max_age=CSRF_MAX_AGE,
        httponly=False,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def csrf_token_for_request(request: Request) -> str:
    session = getattr(request.state, "session", None)
    if session and session.get("csrf"):
        return str(session["csrf"])
    return request.cookies.get(CSRF_COOKIE_NAME) or ""


def issue_csrf(response: Response, settings: Settings) -> str:
    token = secrets.token_urlsafe(32)
    set_csrf_cookie(response, settings, token)
    return token


def verify_csrf(request: Request, *, require_session: bool = True) -> None:
    header = request.headers.get("X-CSRF-Token") or ""
    cookie = request.cookies.get(CSRF_COOKIE_NAME) or ""
    if not header or not cookie or not hmac.compare_digest(header, cookie):
        raise AppError(
            "forbidden",
            "CSRF token missing or invalid. Refresh the page and try again.",
            status_code=403,
        )
    if require_session:
        session = getattr(request.state, "session", None)
        if session is not None and not hmac.compare_digest(str(session.get("csrf", "")), header):
            raise AppError("forbidden", "CSRF token does not match the session.", status_code=403)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def current_session(request: Request) -> dict[str, Any] | None:
    return getattr(request.state, "session", None)


def require_user(request: Request, response: Response) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    token = request.cookies.get(settings.session_cookie_name)
    if not token or settings.session_secret is None:
        raise AppError("unauthorized", "Authentication required.", status_code=401)
    payload = decode_session(token, settings.session_secret.get_secret_value())
    if payload is None:
        raise AppError("unauthorized", "Session expired. Please sign in again.", status_code=401)
    with read_connection(settings) as conn:
        user = repo.get_user(conn, str(payload["uid"]))
        jti = payload.get("jti")
        revoked = bool(jti) and repo.is_session_revoked(conn, str(jti))
    if revoked:
        raise AppError("unauthorized", "Session ended. Please sign in again.", status_code=401)
    if user is None:
        raise AppError("unauthorized", "User no longer exists.", status_code=401)
    request.state.session = payload
    request.state.user = user
    last = int(payload.get("last", 0))
    if time.time() - last >= SESSION_REFRESH_SECONDS:
        refreshed = refresh_session_payload(payload)
        request.state.session = refreshed
        set_session_cookie(response, settings, refreshed)
    return user


def require_csrf(request: Request) -> None:
    verify_csrf(request, require_session=True)


def user_public(user: dict[str, Any]) -> dict[str, Any]:
    return {"id": user["id"], "email": user.get("email"), "timezone": user.get("timezone")}


class RateLimiter:
    """In-memory fixed-window limiter; acceptable for one Uvicorn worker."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            events = self._events.setdefault(key, deque())
            cutoff = now - self.window_seconds
            while events and events[0] < cutoff:
                events.popleft()
            if len(events) >= self.limit:
                retry_after = max(1, int(self.window_seconds - (now - events[0])))
                raise AppError(
                    "rate_limited",
                    f"Too many requests. Try again in {retry_after}s.",
                    status_code=429,
                    retryable=True,
                )
            events.append(now)

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)


def client_key(request: Request) -> str:
    """Use the peer address, not a client-supplied X-Forwarded-For.

    The app is single-user and normally sits behind one proxy; trusting the
    first XFF value lets an attacker rotate the rate-limit key for free.
    """

    return request.client.host if request.client else "unknown"
