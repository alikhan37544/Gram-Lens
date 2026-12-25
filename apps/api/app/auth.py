"""Auth: Argon2id passwords, signed sessions, CSRF, rate limits, Google OAuth.

User *scopes* are the `role` column (ADR-014): `owner` administers, `member`
reads/writes their own data, `viewer` is read-only. A viewer's non-GET request
is refused centrally in `require_user`, so no mutating route can forget the
check.
"""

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
from urllib.parse import urlencode

import httpx
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, Request, Response

from app.config import Settings
from app.db import repo
from app.db.database import read_connection, transaction
from app.errors import AppError

SESSION_IDLE_SECONDS = 7 * 24 * 3600
SESSION_ABSOLUTE_SECONDS = 30 * 24 * 3600
SESSION_REFRESH_SECONDS = 3600
CSRF_COOKIE_NAME = "gramlens_csrf"
CSRF_MAX_AGE = SESSION_ABSOLUTE_SECONDS

ROLE_OWNER = "owner"
ROLE_MEMBER = "member"
ROLE_VIEWER = "viewer"
VALID_ROLES = frozenset({ROLE_OWNER, ROLE_MEMBER, ROLE_VIEWER})
VALID_STATUSES = frozenset({"active", "disabled"})

GOOGLE_STATE_COOKIE = "gramlens_oauth_state"
GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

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
    if user.get("status") != "active":
        raise AppError(
            "forbidden",
            "This account has been disabled. Ask the owner for access.",
            status_code=403,
        )
    # One choke point for the read-only scope. Routes are not individually
    # trusted to remember it.
    if user.get("role") == ROLE_VIEWER and request.method not in {"GET", "HEAD", "OPTIONS"}:
        raise AppError(
            "forbidden",
            "This account is read-only. Ask the owner for a member scope.",
            status_code=403,
        )
    request.state.session = payload
    request.state.user = user
    last = int(payload.get("last", 0))
    if time.time() - last >= SESSION_REFRESH_SECONDS:
        refreshed = refresh_session_payload(payload)
        request.state.session = refreshed
        set_session_cookie(response, settings, refreshed)
    return user


def require_role(*roles: str):
    """Dependency factory: owner-only endpoints, e.g. `require_role(ROLE_OWNER)`."""

    allowed = frozenset(roles)

    def dependency(
        request: Request, response: Response, user: dict = Depends(require_user)  # noqa: B008
    ) -> dict:
        del request, response
        if user.get("role") not in allowed:
            raise AppError(
                "forbidden",
                "Your account does not have the scope required for this action.",
                status_code=403,
            )
        return user

    return dependency


def require_csrf(request: Request) -> None:
    verify_csrf(request, require_session=True)


def user_public(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "email": user.get("email"),
        "timezone": user.get("timezone"),
        "role": user.get("role") or ROLE_MEMBER,
        "status": user.get("status") or "active",
        "auth_provider": user.get("auth_provider") or "password",
    }


# ---------------------------------------------------------------------------
# Google OAuth (authorization-code flow, server-side exchange)
# ---------------------------------------------------------------------------


def begin_google_login(settings: Settings) -> tuple[str, str]:
    """Return (authorize_url, state). The caller stores `state` in a cookie."""

    state = secrets.token_urlsafe(32)
    params = {
        "client_id": settings.google_client_id or "",
        "redirect_uri": settings.resolved_oauth_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTHORIZE_URL}?{urlencode(params)}", state


def set_oauth_state_cookie(response: Response, settings: Settings, state: str) -> None:
    response.set_cookie(
        key=GOOGLE_STATE_COOKIE,
        value=state,
        max_age=settings.oauth_state_ttl_seconds,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/api/auth/google",
    )


def clear_oauth_state_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=GOOGLE_STATE_COOKIE,
        path="/api/auth/google",
        secure=settings.is_production,
        samesite="lax",
        httponly=True,
    )


def verify_oauth_state(request: Request) -> str:
    cookie = request.cookies.get(GOOGLE_STATE_COOKIE) or ""
    supplied = request.query_params.get("state") or ""
    if not cookie or not supplied or not hmac.compare_digest(cookie, supplied):
        raise AppError(
            "forbidden",
            "Sign-in state did not match. Start the Google sign-in again.",
            status_code=403,
        )
    return supplied


async def exchange_google_identity(settings: Settings, code: str) -> dict[str, Any]:
    """Exchange the code and read the identity from Google's userinfo endpoint.

    Calling userinfo with the access token avoids hand-rolling ID-token
    signature validation while still resting on TLS to Google. No token is
    logged or persisted.
    """

    timeout = 10.0
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            token_response = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_client_id or "",
                    "client_secret": (
                        settings.google_client_secret.get_secret_value()
                        if settings.google_client_secret
                        else ""
                    ),
                    "redirect_uri": settings.resolved_oauth_redirect_uri,
                    "grant_type": "authorization_code",
                },
                headers={"Accept": "application/json"},
            )
            if token_response.status_code != 200:
                raise AppError(
                    "unauthorized",
                    "Google rejected the sign-in. Please try again.",
                    status_code=401,
                )
            access_token = token_response.json().get("access_token")
            if not access_token:
                raise AppError(
                    "unauthorized", "Google did not return an access token.", status_code=401
                )
            info = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if info.status_code != 200:
                raise AppError(
                    "unauthorized", "Could not read your Google profile.", status_code=401
                )
            payload = info.json()
    except httpx.HTTPError as exc:
        raise AppError(
            "provider_error",
            "Could not reach Google. Please try again.",
            status_code=502,
            retryable=True,
        ) from exc

    return {
        "sub": str(payload.get("sub") or ""),
        "email": str(payload.get("email") or "").strip().lower(),
        "email_verified": bool(payload.get("email_verified")),
        "name": payload.get("name"),
    }


def google_email_allowed(settings: Settings, email: str, email_verified: bool) -> bool:
    if not email_verified or not email:
        return False
    normalized = email.strip().lower()
    if normalized in settings.allowed_emails:
        return True
    domain = normalized.rsplit("@", 1)[-1]
    if domain in settings.allowed_domains:
        return True
    return bool(settings.google_allow_signup)


def login_with_google(settings: Settings, identity: dict[str, Any]) -> dict[str, Any]:
    """Resolve or create the account for a verified Google identity."""

    sub = identity.get("sub") or ""
    email = identity.get("email") or ""
    if not sub or not email:
        raise AppError("unauthorized", "Google did not return an account id.", status_code=401)
    if not google_email_allowed(settings, email, bool(identity.get("email_verified"))):
        raise AppError(
            "forbidden",
            "This Google account is not on the tester list. Ask the owner to add your email.",
            status_code=403,
        )

    with transaction(settings) as conn:
        user = repo.get_user_by_google_sub(conn, sub)
        if user is None:
            user = repo.get_user_by_email(conn, email)
            if user is not None:
                # Link an allowlisted email to its existing account rather than
                # creating a duplicate that would split the user's meals.
                repo.update_user_identity(
                    conn, user["id"], google_sub=sub, auth_provider="google"
                )
                user = repo.get_user(conn, user["id"])
        if (
            user is None
            and settings.owner_email
            and email == settings.owner_email.strip().lower()
        ):
            # The seeded owner predates Google sign-in and has no email to
            # match on. Claim that row so existing meals stay with the owner.
            legacy = repo.find_claimable_owner(conn)
            if legacy is not None:
                repo.update_user_identity(
                    conn,
                    legacy["id"],
                    email=email,
                    google_sub=sub,
                    auth_provider="google",
                )
                user = repo.get_user(conn, legacy["id"])
        if user is None:
            existing = repo.first_user(conn)
            role = ROLE_OWNER if existing is None else ROLE_MEMBER
            if settings.owner_email and email == settings.owner_email.strip().lower():
                role = ROLE_OWNER
            user = repo.create_user(
                conn,
                user_id=new_user_id(),
                email=email,
                password_hash="",
                timezone=settings.timezone,
                role=role,
                auth_provider="google",
                google_sub=sub,
            )
        assert user is not None
        if user.get("status") != "active":
            raise AppError(
                "forbidden",
                "This account has been disabled. Ask the owner for access.",
                status_code=403,
            )
        repo.ensure_profile(conn, user["id"])
        repo.ensure_kitchenware_defaults(conn, user["id"])
        repo.touch_user_login(conn, user["id"])
        user = repo.get_user(conn, user["id"]) or user
    return user


def new_user_id() -> str:
    return f"user_{secrets.token_hex(8)}"


# ---------------------------------------------------------------------------
# Device-link sign-in (ADR-023)
# ---------------------------------------------------------------------------

DEVICE_CODE_TTL_SECONDS = 600
DEVICE_POLL_INTERVAL_SECONDS = 2
# No I/L/O/0/1: the user reads this aloud or retypes it from a phone screen.
USER_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def new_device_credentials() -> tuple[str, str]:
    """Return (device_code, user_code). Only the hash of the first is stored."""

    device_code = secrets.token_urlsafe(32)
    raw = "".join(secrets.choice(USER_CODE_ALPHABET) for _ in range(8))
    return device_code, f"{raw[:4]}-{raw[4:]}"


def normalize_user_code(raw: str) -> str:
    cleaned = "".join(ch for ch in (raw or "").upper() if ch.isalnum())
    if len(cleaned) != 8:
        return ""
    return f"{cleaned[:4]}-{cleaned[4:]}"


def hash_device_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def issue_session_token(settings: Settings, user_id: str) -> tuple[str, str]:
    """Create a signed session and return (cookie_value, csrf_token)."""

    csrf = secrets.token_urlsafe(32)
    payload = new_session_payload(user_id, csrf)
    secret = settings.session_secret.get_secret_value() if settings.session_secret else ""
    return encode_session(payload, secret), csrf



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

    The app is owner-operated and normally sits behind one proxy; trusting the
    first XFF value lets an attacker rotate the rate-limit key for free.
    """

    return request.client.host if request.client else "unknown"
