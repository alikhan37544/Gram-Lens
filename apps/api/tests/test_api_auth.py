"""Auth API flow and CSRF enforcement."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD, login


def test_unauthenticated_me(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"
    assert response.json()["error"]["request_id"]


def test_login_requires_csrf(client: TestClient) -> None:
    response = client.get("/api/auth/csrf")
    assert response.status_code == 200
    assert "gramlens_csrf" in response.cookies
    response = client.post("/api/auth/login", json={"password": TEST_PASSWORD})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_login_wrong_password(client: TestClient) -> None:
    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/auth/login",
        json={"password": "wrong"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 401


def test_login_logout_flow(client: TestClient) -> None:
    csrf = login(client)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["id"]
    assert body["csrf_token"] == csrf
    settings = client.app.state.settings
    stolen = client.cookies.get(settings.session_cookie_name)
    assert stolen
    logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    replay = client.get(
        "/api/auth/me",
        headers={"Cookie": f"{settings.session_cookie_name}={stolen}"},
    )
    assert replay.status_code == 401


def test_login_rate_limit(client: TestClient) -> None:
    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
    for _ in range(5):
        response = client.post(
            "/api/auth/login",
            json={"password": "wrong"},
            headers={"X-CSRF-Token": csrf},
        )
        assert response.status_code == 401
    blocked = client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"X-CSRF-Token": csrf},
    )
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_analyze_requires_csrf(client: TestClient) -> None:
    login(client)
    response = client.post(
        "/api/meals/analyze",
        files={"photos": ("meal.png", b"not-an-image", "image/png")},
        data={"metadata": "{}"},
    )
    assert response.status_code == 403


def test_health_is_public_and_admin_health_is_not(client: TestClient) -> None:
    public = client.get("/api/health")
    assert public.status_code == 200
    assert public.json() == {"status": "ok"}
    assert client.get("/api/admin/health").status_code == 401
    login(client)
    admin = client.get("/api/admin/health")
    assert admin.status_code == 200
    payload = admin.json()
    assert payload["database"]["ok"] is True
    assert "deepinfra" in payload["provider"]["keys_configured"]
    assert "api_key" not in str(payload).lower()
