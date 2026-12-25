"""Google OAuth, user scopes, and per-user quota (ADR-014).

No network: `exchange_google_identity` is patched. Tests use a throwaway DB.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.config import Settings
from app.db import database, repo
from app.errors import AppError
from app.main import create_app
from app.routes import auth as auth_routes
from app.routes.meals import _check_user_quota
from fastapi.testclient import TestClient

from tests.conftest import TEST_HASH, TEST_SECRET, build_nutrition_db, write_env

GOOGLE_ENV = {
    "AUTH_MODE": "both",
    "GOOGLE_CLIENT_ID": "test-client.apps.googleusercontent.com",
    "GOOGLE_CLIENT_SECRET": "test-client-secret",
    "GOOGLE_ALLOWED_EMAILS": "friend@example.com, second@example.com",
}


def _settings(tmp_path: Path, extra: dict[str, str] | None = None) -> Settings:
    build_nutrition_db(tmp_path / "data" / "nutrition.db")
    values = {
        "APP_PASSWORD_HASH": TEST_HASH,
        "SESSION_SECRET": TEST_SECRET,
        **GOOGLE_ENV,
    }
    values.update(extra or {})
    return Settings(_env_file=write_env(tmp_path, values))


@pytest.fixture
def google_settings(tmp_path: Path) -> Settings:
    return _settings(tmp_path)


@pytest.fixture
def google_client(google_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(google_settings)) as client:
        yield client


def _patch_identity(
    monkeypatch: pytest.MonkeyPatch,
    *,
    email: str = "friend@example.com",
    sub: str = "google-sub-1",
    verified: bool = True,
) -> None:
    async def fake(settings: Settings, code: str) -> dict:
        assert code == "good-code"
        return {"sub": sub, "email": email, "email_verified": verified, "name": "Friend"}

    monkeypatch.setattr(auth_routes, "exchange_google_identity", fake)


def _start(client: TestClient) -> dict[str, str]:
    response = client.get("/api/auth/google/start", follow_redirects=False)
    assert response.status_code == 302, response.text
    return dict(response.cookies)


def test_google_start_builds_authorize_url(google_client: TestClient) -> None:
    response = google_client.get("/api/auth/google/start", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fapi%2Fauth%2Fgoogle%2Fcallback" in location
    assert "scope=openid+email+profile" in location
    assert "gramlens_oauth_state" in response.cookies


def test_google_callback_rejects_state_mismatch(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch)
    _start(google_client)
    response = google_client.get(
        "/api/auth/google/callback?code=good-code&state=not-the-cookie-state",
        follow_redirects=False,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_google_callback_rejects_email_outside_allowlist(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch, email="stranger@example.com")
    client = google_client
    cookies = _start(client)
    state = cookies["gramlens_oauth_state"]
    response = client.get(
        f"/api/auth/google/callback?code=good-code&state={state}",
        follow_redirects=False,
    )
    assert response.status_code == 403
    assert "tester list" in response.json()["error"]["message"]


def test_google_callback_rejects_unverified_email(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch, verified=False)
    cookies = _start(google_client)
    response = google_client.get(
        f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
        follow_redirects=False,
    )
    assert response.status_code == 403


def test_google_callback_creates_member_session(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch)
    cookies = _start(google_client)
    response = google_client.get(
        f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"].startswith("http://localhost:3000/login")

    me = google_client.get("/api/auth/me")
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["email"] == "friend@example.com"
    assert body["user"]["role"] == "member"
    assert body["user"]["status"] == "active"
    assert body["user"]["auth_provider"] == "google"

    # A second sign-in must resolve the same account, not create a duplicate.
    cookies = _start(google_client)
    google_client.get(
        f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
        follow_redirects=False,
    )
    again = google_client.get("/api/auth/me").json()["user"]
    assert again["id"] == body["user"]["id"]


def test_google_links_existing_password_account_by_email(
    google_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    database.init_db(google_settings)
    with database.transaction(google_settings) as conn:
        existing = repo.create_user(
            conn,
            user_id="user_existing",
            email="friend@example.com",
            password_hash=TEST_HASH,
            timezone="Asia/Kolkata",
        )
    _patch_identity(monkeypatch, sub="google-sub-linked")
    with TestClient(create_app(google_settings)) as client:
        cookies = _start(client)
        client.get(
            f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
            follow_redirects=False,
        )
        me = client.get("/api/auth/me").json()["user"]
    assert me["id"] == existing["id"]


def test_google_signup_disabled_creates_nobody(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    settings = _settings(
        tmp_path,
        {
            "GOOGLE_ALLOWED_EMAILS": "",
            "GOOGLE_ALLOW_SIGNUP": "false",
            "AUTH_MODE": "password",
        },
    )
    # Password mode means Google is off entirely; the start endpoint refuses.
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/auth/google/start", follow_redirects=False)
    assert response.status_code == 400


def test_owner_sees_users_and_can_set_scopes(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch)
    cookies = _start(google_client)
    google_client.get(
        f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
        follow_redirects=False,
    )
    member = google_client.get("/api/auth/me").json()
    member_id = member["user"]["id"]

    # Owner (seeded local user) lists users.
    settings = google_client.app.state.settings
    from tests.conftest import TEST_PASSWORD

    login_csrf = google_client.get("/api/auth/csrf").json()["csrf_token"]
    assert (
        google_client.post(
            "/api/auth/login",
            json={"password": TEST_PASSWORD},
            headers={"X-CSRF-Token": login_csrf},
        ).status_code
        == 200
    )
    owner_csrf = google_client.get("/api/auth/me").json()["csrf_token"]
    listing = google_client.get("/api/users")
    assert listing.status_code == 200
    ids = {row["id"] for row in listing.json()}
    assert member_id in ids

    updated = google_client.patch(
        f"/api/users/{member_id}",
        json={"role": "viewer"},
        headers={"X-CSRF-Token": owner_csrf},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["role"] == "viewer"
    assert settings.google_enabled is True


def test_member_cannot_administer_users(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch)
    cookies = _start(google_client)
    google_client.get(
        f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
        follow_redirects=False,
    )
    assert google_client.get("/api/users").status_code == 403


def test_viewer_is_read_only(
    google_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _patch_identity(monkeypatch)
    cookies = _start(google_client)
    google_client.get(
        f"/api/auth/google/callback?code=good-code&state={cookies['gramlens_oauth_state']}",
        follow_redirects=False,
    )
    me = google_client.get("/api/auth/me").json()
    settings = google_client.app.state.settings
    with database.transaction(settings) as conn:
        repo.update_user_scope(conn, me["user"]["id"], role="viewer")

    assert google_client.get("/api/meals").status_code == 200
    refused = google_client.post(
        "/api/meals/analyze",
        files={"photos": ("meal.png", b"not-an-image", "image/png")},
        data={"metadata": "{}"},
        headers={"X-CSRF-Token": me["csrf_token"]},
    )
    assert refused.status_code == 403
    assert "read-only" in refused.json()["error"]["message"]


def test_disabled_user_session_is_refused(google_client: TestClient) -> None:
    from tests.conftest import login

    login(google_client)
    me = google_client.get("/api/auth/me").json()
    settings = google_client.app.state.settings
    with database.transaction(settings) as conn:
        repo.update_user_scope(conn, me["user"]["id"], status="disabled")
    response = google_client.get("/api/auth/me")
    assert response.status_code == 403
    assert "disabled" in response.json()["error"]["message"]


def test_per_user_daily_meal_quota(settings: Settings) -> None:
    database.init_db(settings)
    with database.transaction(settings) as conn:
        user = repo.create_user(
            conn,
            user_id="user_quota",
            email=None,
            password_hash=TEST_HASH,
            timezone="Asia/Kolkata",
        )
        for index in range(2):
            repo.create_meal(
                conn,
                {
                    "id": f"meal_{index}",
                    "user_id": user["id"],
                    "eaten_at": "2026-12-10T12:00:00+05:30",
                    "local_date": "2026-12-10",
                    "status": "saved",
                },
            )
    settings.per_user_daily_meals = 2
    with database.read_connection(settings) as conn, pytest.raises(AppError) as excinfo:
        _check_user_quota(settings, conn, user)
    assert excinfo.value.status_code == 429
    assert "Daily limit" in excinfo.value.message


def test_oauth_state_cookie_is_httponly(google_client: TestClient) -> None:
    response = google_client.get("/api/auth/google/start", follow_redirects=False)
    cookie_header = response.headers["set-cookie"]
    assert "HttpOnly" in cookie_header
    assert "Path=/api/auth/google" in cookie_header


def test_schema_version_is_current(settings: Settings) -> None:
    database.init_db(settings)
    with database.read_connection(settings) as conn:
        version = database.schema_version_conn(conn)
    assert version == "4"
    with sqlite3.connect(database.database_path(settings)) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        meal_columns = {row[1] for row in conn.execute("PRAGMA table_info(meals)")}
        item_columns = {row[1] for row in conn.execute("PRAGMA table_info(meal_items)")}
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
    assert {"role", "status", "auth_provider", "google_sub", "last_login_at"} <= columns
    assert "meal_category" in meal_columns
    assert "helpings" in item_columns
    assert "device_auth_codes" in tables


def test_owner_email_claims_the_seeded_owner_account(tmp_path: Path) -> None:
    from app import auth as auth_mod

    settings = _settings(
        tmp_path,
        {
            "GOOGLE_ALLOWED_EMAILS": "owner@example.com, friend@example.com",
            "OWNER_EMAIL": "owner@example.com",
        },
    )
    database.init_db(settings)
    with database.transaction(settings) as conn:
        repo.create_user(
            conn,
            user_id="user_local",
            email=None,
            password_hash=TEST_HASH,
            timezone="Asia/Kolkata",
            role="owner",
        )
    claimed = auth_mod.login_with_google(
        settings,
        {"sub": "google-owner", "email": "owner@example.com", "email_verified": True},
    )
    assert claimed["id"] == "user_local"
    assert claimed["role"] == "owner"
    assert claimed["email"] == "owner@example.com"
    assert claimed["google_sub"] == "google-owner"

    friend = auth_mod.login_with_google(
        settings,
        {"sub": "google-friend", "email": "friend@example.com", "email_verified": True},
    )
    assert friend["id"] != "user_local"
    assert friend["role"] == "member"
