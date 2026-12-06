"""Export manifest/ZIP and account deletion cascade."""

from __future__ import annotations

import io
import sqlite3
import zipfile

from app.db.database import database_path
from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD, login
from tests.helpers import analyze_meal


def test_export_json_and_zip(client: TestClient, settings) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    response = client.get("/api/export")
    assert response.status_code == 200
    payload = response.json()
    assert payload["manifest"]["counts"]["meals"] == 1
    assert "password_hash" not in str(payload["manifest"]["user"])
    assert payload["meals"][0]["id"] == meal_id
    assert payload["meals"][0]["items"]
    assert "kcal" in payload["meals_csv"]
    assert payload["personal_foods"] == []

    zipped = client.get("/api/export", params={"photos": 1})
    assert zipped.status_code == 200
    assert zipped.headers["content-type"] == "application/zip"
    archive = zipfile.ZipFile(io.BytesIO(zipped.content))
    names = archive.namelist()
    assert "manifest.json" in names
    assert "meals.csv" in names
    assert any(name.startswith("photos/") for name in names)


def test_delete_account_requires_password_and_confirm(client: TestClient, settings) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    raw_dir = settings.data_dir / "eval" / "raw" / meal_id
    assert raw_dir.exists()
    bad_confirm = client.request(
        "DELETE",
        "/api/me",
        json={"password": TEST_PASSWORD, "confirm": "delete"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_confirm.status_code == 400
    bad_password = client.request(
        "DELETE",
        "/api/me",
        json={"password": "wrong", "confirm": "DELETE"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_password.status_code == 403
    response = client.request(
        "DELETE",
        "/api/me",
        json={"password": TEST_PASSWORD, "confirm": "DELETE"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 200
    assert response.json() == {"deleted": True}
    assert client.get("/api/auth/me").status_code == 401

    conn = sqlite3.connect(database_path(settings))
    try:
        for table in ("users", "meals", "meal_items", "meal_photos", "jobs", "llm_calls"):
            count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            assert count == 0, table
    finally:
        conn.close()
    user_dir = settings.photo_storage_dir / "user_local"
    assert not user_dir.exists()
    assert not raw_dir.exists()

    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
    login_again = client.post(
        "/api/auth/login",
        json={"password": TEST_PASSWORD},
        headers={"X-CSRF-Token": csrf},
    )
    assert login_again.status_code == 401
