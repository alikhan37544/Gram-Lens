"""End-to-end analyze with the deterministic mock provider."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import login
from tests.helpers import analyze_meal, job_for, meal_for


def test_analyze_pipeline_and_photos(client: TestClient) -> None:
    csrf = login(client)
    result = analyze_meal(client, csrf)
    body = result["response"].json()
    assert set(body) == {"job_id", "meal_id", "status"}
    assert body["status"] == "queued"

    job = job_for(client, body["job_id"])
    assert job["status"] == "done"
    assert job["stage"] == "done"
    assert job["progress"] == 1.0
    assert job["provider"] == "mock"
    assert job["attempt"] == 1
    assert job["error"] is None

    meal = meal_for(client, body["meal_id"])
    assert meal["status"] == "review"
    assert meal["provider"] == "mock"
    assert meal["fallback_used"] is False
    assert meal["title"] == "Dal, rice and roti"
    assert len(meal["items"]) == 3
    assert len(meal["photos"]) == 1
    assert meal["totals"]["kcal"] > 0
    assert len(meal["items"]) == 3

    confidences = [item["confidence"] for item in meal["items"]]
    assert confidences == sorted(confidences)
    for item in meal["items"]:
        assert item["per_100g"] is not None
        assert item["grams"] > 0
        assert item["kcal"] > 0
        assert item["source"] in {"gramlens_curated", "usda", "personal", "demo", "none"}
        assert len(item["grams_range"]) == 2
        assert len(item["kcal_range"]) == 2
        assert item["kcal_range"][0] <= item["kcal"] <= item["kcal_range"][1]

    photo_url = meal["photos"][0]["url"]
    photo = client.get(photo_url)
    assert photo.status_code == 200
    assert photo.headers["content-type"] == "image/jpeg"
    thumb = client.get(f"{photo_url}?thumb=1")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"


def test_demo_meal_without_provider_call(client: TestClient) -> None:
    csrf = login(client)
    response = client.post("/api/meals/demo", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 201, response.text
    meal = response.json()
    assert meal["status"] == "review"
    assert meal["provider"] == "demo"
    assert meal["cost_usd"] == 0
    assert len(meal["items"]) >= 2
    assert meal["totals"]["kcal"] > 0


def test_failed_pipeline_preserves_photos_and_reports_error(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf, note="MOCK_FAIL")
    body = analyzed["response"].json()
    job = job_for(client, body["job_id"])
    assert job["status"] == "failed"
    assert job["error"] is not None
    assert job["error"]["code"] == "provider_error"
    meal = meal_for(client, body["meal_id"])
    assert meal["status"] == "failed"
    assert len(meal["photos"]) == 1
    photo = client.get(meal["photos"][0]["url"])
    assert photo.status_code == 200
    assert meal["items"] == []


def test_analyze_rejects_bad_metadata_and_bad_images(client: TestClient) -> None:
    csrf = login(client)
    response = client.post(
        "/api/meals/analyze",
        files={"photos": ("meal.png", b"not-an-image", "image/png")},
        data={"metadata": "not json"},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    response = client.post(
        "/api/meals/analyze",
        files={"photos": ("meal.png", b"not-an-image", "image/png")},
        data={"metadata": '{"idempotency_key": "x"}'},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    response = client.post(
        "/api/meals/analyze",
        files={"photos": ("meal.jpg", b"garbage-bytes", "image/jpeg")},
        data={"metadata": '{"idempotency_key": "y"}'},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 400
    assert "JPEG" in response.json()["error"]["message"]


def test_analyze_honours_capture_oil_level(client: TestClient) -> None:
    csrf = login(client)
    result = analyze_meal(client, csrf, oil_level="rich")
    assert result["response"].status_code == 202, result["response"].text
    meal_id = result["response"].json()["meal_id"]
    meal = meal_for(client, meal_id)
    assert meal["oil_level"] == "rich"


def test_store_photos_rejects_pixel_bomb(client, monkeypatch) -> None:
    from io import BytesIO

    from PIL import Image

    from app import image_utils
    from app.errors import AppError
    from tests.conftest import png_image

    monkeypatch.setattr(image_utils, "MAX_IMAGE_PIXELS", 1_000_000)
    big = BytesIO()
    Image.new("RGB", (1200, 1000), (200, 180, 120)).save(big, format="PNG")
    settings = client.app.state.settings
    try:
        image_utils.store_photos(
            settings,
            user_id="u_test",
            meal_id="m_test",
            uploads=[(big.getvalue(), "top_down")],
        )
    except AppError as exc:
        assert exc.status_code == 400
        assert "too many pixels" in exc.message
    else:
        raise AssertionError("pixel bomb was accepted")
