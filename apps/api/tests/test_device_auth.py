"""Device-link sign-in for the Android client (ADR-023)."""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from app.auth import hash_device_code
from app.config import Settings
from app.db import database
from app.main import create_app
from fastapi.testclient import TestClient

from tests.conftest import TEST_HASH, TEST_SECRET, build_nutrition_db, login, write_env

DEVICE_ENV = {
    "APP_PASSWORD_HASH": TEST_HASH,
    "SESSION_SECRET": TEST_SECRET,
    "AUTH_MODE": "both",
    "GOOGLE_CLIENT_ID": "test-client.apps.googleusercontent.com",
    "GOOGLE_CLIENT_SECRET": "test-secret",
    "GOOGLE_ALLOWED_EMAILS": "friend@example.com",
}


def _settings(tmp_path: Path) -> Settings:
    build_nutrition_db(tmp_path / "data" / "nutrition.db")
    return Settings(_env_file=write_env(tmp_path, DEVICE_ENV))


@pytest.fixture
def device_client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(_settings(tmp_path))) as client:
        yield client


def _start(client: TestClient) -> dict:
    response = client.post("/api/auth/device/start")
    assert response.status_code == 200, response.text
    return response.json()


def test_device_start_returns_short_code_and_poll_is_pending(
    device_client: TestClient,
) -> None:
    started = _start(device_client)
    assert len(started["device_code"]) >= 40
    assert len(started["user_code"]) == 9 and "-" in started["user_code"]
    assert started["verification_url"].split("?")[0].endswith("/link")
    assert started["user_code"] in started["verification_url"]
    poll = device_client.post(
        "/api/auth/device/poll", json={"device_code": started["device_code"]}
    )
    assert poll.status_code == 200
    assert poll.json()["status"] == "pending"
    assert poll.json()["session_token"] is None


def test_device_code_is_stored_hashed(device_client: TestClient) -> None:
    started = _start(device_client)
    settings = device_client.app.state.settings
    with database.read_connection(settings) as conn:
        rows = conn.execute("SELECT device_code_hash, user_code FROM device_auth_codes").fetchall()
    stored = {row["device_code_hash"] for row in rows}
    assert started["device_code"] not in stored
    assert hash_device_code(started["device_code"]) in stored


def test_approve_then_poll_returns_a_single_use_session(
    device_client: TestClient,
) -> None:
    started = _start(device_client)
    csrf = login(device_client)
    approve = device_client.post(
        "/api/auth/device/approve",
        json={"user_code": started["user_code"].lower()},  # case-insensitive
        headers={"X-CSRF-Token": csrf},
    )
    assert approve.status_code == 200, approve.text
    assert approve.json()["ok"] is True

    poll = device_client.post(
        "/api/auth/device/poll", json={"device_code": started["device_code"]}
    )
    body = poll.json()
    assert body["status"] == "approved"
    assert body["session_token"]
    assert body["csrf_token"]
    assert body["user"]["role"] == "owner"

    # The session token is a real session for the same user.
    second = TestClient(device_client.app)
    second.cookies.set("gramlens_session", body["session_token"])
    me = second.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["id"] == body["user"]["id"]

    # Single use: polling again is "expired".
    again = device_client.post(
        "/api/auth/device/poll", json={"device_code": started["device_code"]}
    )
    assert again.json()["status"] == "expired"


def test_approve_rejects_unknown_code(device_client: TestClient) -> None:
    csrf = login(device_client)
    response = device_client.post(
        "/api/auth/device/approve",
        json={"user_code": "ABCD-EFGH"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 404


def test_approve_requires_sign_in(device_client: TestClient) -> None:
    started = _start(device_client)
    response = device_client.post(
        "/api/auth/device/approve", json={"user_code": started["user_code"]}
    )
    assert response.status_code == 401


def test_expired_code_is_reported_and_deleted(device_client: TestClient) -> None:
    started = _start(device_client)
    settings = device_client.app.state.settings
    with database.transaction(settings) as conn:
        conn.execute(
            "UPDATE device_auth_codes SET expires_at = ?", (int(time.time()) - 5,)
        )
    poll = device_client.post(
        "/api/auth/device/poll", json={"device_code": started["device_code"]}
    )
    assert poll.json()["status"] == "expired"
    with sqlite3.connect(database.database_path(settings)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM device_auth_codes").fetchone()[0] == 0


def test_disabled_account_is_refused_at_poll(device_client: TestClient) -> None:
    started = _start(device_client)
    csrf = login(device_client)
    device_client.post(
        "/api/auth/device/approve",
        json={"user_code": started["user_code"]},
        headers={"X-CSRF-Token": csrf},
    )
    settings = device_client.app.state.settings
    from app.db import repo

    with database.transaction(settings) as conn:
        user = repo.first_user(conn)
        assert user is not None
        repo.update_user_scope(conn, user["id"], status="disabled")
    poll = device_client.post(
        "/api/auth/device/poll", json={"device_code": started["device_code"]}
    )
    assert poll.status_code == 403


def test_device_start_requires_a_sign_in_method(tmp_path: Path) -> None:
    build_nutrition_db(tmp_path / "data" / "nutrition.db")
    # Google off, password on: still allowed (owner can link a device).
    settings = Settings(_env_file=write_env(tmp_path, {"APP_PASSWORD_HASH": TEST_HASH}))
    with TestClient(create_app(settings)) as client:
        assert client.post("/api/auth/device/start").status_code == 200
