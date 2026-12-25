"""Web lookup is capped, opt-in, and candidate-only (ADR-022)."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.config import Settings
from app.db import database
from app.main import create_app
from app.search import brave_search, parse_per_100g
from fastapi.testclient import TestClient

from tests.conftest import TEST_HASH, TEST_SECRET, build_nutrition_db, login, write_env

SEARCH_ENV = {
    "APP_PASSWORD_HASH": TEST_HASH,
    "SESSION_SECRET": TEST_SECRET,
    "SEARCH_PROVIDER": "brave",
    "SEARCH_ENABLED": "true",
    "SEARCH_API_KEY": "test-search-key",
    "SEARCH_DAILY_CALL_CAP": "2",
}


def _settings(tmp_path: Path, extra: dict[str, str] | None = None) -> Settings:
    build_nutrition_db(tmp_path / "data" / "nutrition.db")
    return Settings(_env_file=write_env(tmp_path, {**SEARCH_ENV, **(extra or {})}))


def test_parse_only_reads_explicit_per_100g() -> None:
    assert parse_per_100g("Paneer: 265 kcal per 100 g, 18 g protein") == {
        "energy_kcal": 265.0,
        "protein_g": 18.0,
    }
    # Prose portions are not converted into per-100g values.
    assert parse_per_100g("A bowl has about 300 calories") == {}
    # Implausible energy is treated as a parsing artifact.
    assert parse_per_100g("per 100 g: 1200 kcal") == {}


def test_web_lookup_disabled_returns_no_candidates(tmp_path: Path) -> None:
    settings = _settings(tmp_path, {"SEARCH_ENABLED": "false", "SEARCH_PROVIDER": "none"})
    with TestClient(create_app(settings)) as client:
        login(client)
        body = client.get("/api/auth/me").json()
        response = client.post(
            "/api/foods/web-lookup",
            json={"query": "branded muesli"},
            headers={"X-CSRF-Token": body["csrf_token"]},
        )
    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert response.json()["candidates"] == []


def test_web_lookup_returns_candidates_and_enforces_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(tmp_path)

    async def fake_search(settings: Settings, query: str) -> list:
        from app.search import WebCandidate

        assert "nutrition per 100 g" in query
        return [
            WebCandidate(
                title="Muesli nutrition",
                url="https://example.com/muesli",
                domain="example.com",
                snippet="Per 100 g: 380 kcal, 9 g protein",
                per_100g={"energy_kcal": 380.0, "protein_g": 9.0},
            )
        ]

    monkeypatch.setattr("app.routes.foods.brave_search", fake_search)
    with TestClient(create_app(settings)) as client:
        login(client)
        csrf = client.get("/api/auth/me").json()["csrf_token"]
        first = client.post(
            "/api/foods/web-lookup",
            json={"query": "muesli"},
            headers={"X-CSRF-Token": csrf},
        )
        assert first.status_code == 200, first.text
        payload = first.json()
        assert payload["enabled"] is True
        assert payload["candidates"][0]["domain"] == "example.com"
        assert payload["candidates"][0]["per_100g"]["energy_kcal"] == 380.0
        assert "unverified" in payload["note"]

        client.post(
            "/api/foods/web-lookup",
            json={"query": "muesli"},
            headers={"X-CSRF-Token": csrf},
        )
        third = client.post(
            "/api/foods/web-lookup",
            json={"query": "muesli"},
            headers={"X-CSRF-Token": csrf},
        )
    assert third.status_code == 429


def test_web_lookup_requires_csrf(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        login(client)
        response = client.post("/api/foods/web-lookup", json={"query": "muesli"})
    assert response.status_code == 403


def test_personal_food_keeps_web_provenance(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    with TestClient(create_app(settings)) as client:
        login(client)
        csrf = client.get("/api/auth/me").json()["csrf_token"]
        created = client.post(
            "/api/foods/personal",
            json={
                "name": "Branded muesli",
                "per_100g": {"energy_kcal": 380, "protein_g": 9},
                "source": "web",
                "source_url": "https://example.com/muesli",
            },
            headers={"X-CSRF-Token": csrf},
        )
    assert created.status_code == 201, created.text
    assert created.json()["source"] == "web"
    with database.read_connection(settings) as conn:
        row = conn.execute(
            "SELECT source, source_url FROM personal_foods WHERE id = ?",
            (created.json()["id"],),
        ).fetchone()
    assert row["source"] == "web"
    assert row["source_url"] == "https://example.com/muesli"


def test_brave_search_refuses_when_disabled(tmp_path: Path) -> None:
    settings = _settings(tmp_path, {"SEARCH_ENABLED": "false", "SEARCH_PROVIDER": "none"})
    import asyncio

    assert asyncio.run(brave_search(settings, "muesli")) == []
