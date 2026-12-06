"""Meal review/edit/list/today/delete flows."""

from __future__ import annotations

import pytest
from app.db import database
from fastapi.testclient import TestClient

from tests.conftest import login
from tests.helpers import analyze_meal, meal_for


def test_patch_grams_oil_add_and_remove(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    original = meal_for(client, meal_id)
    first_item = original["items"][0]
    original_kcal = original["totals"]["kcal"]
    remove_item = original["items"][-1]

    search = client.get("/api/foods/search", params={"q": "curd"})
    assert search.status_code == 200
    curd = next(item for item in search.json()["items"] if item["id"] == "food:curd")

    patch = {
        "oil_level": "rich",
        "items": [
            {"id": first_item["id"], "grams": 240, "oil_level": "rich"},
            {
                "id": "new",
                "name": "Curd",
                "grams": 100,
                "food_id": curd["id"],
                "eaten_fraction": 1.0,
            },
            {"id": remove_item["id"], "remove": True},
        ],
    }
    response = client.patch(
        f"/api/meals/{meal_id}", json=patch, headers={"X-CSRF-Token": csrf}
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["status"] == "saved"
    assert updated["oil_level"] == "rich"
    assert updated["totals"]["kcal"] > original_kcal
    assert len(updated["items"]) == len(original["items"]) - 1 + 1
    assert not any(item["id"] == remove_item["id"] for item in updated["items"])
    curd_item = next(item for item in updated["items"] if item["name"] == "Curd")
    assert curd_item["source"] == "usda"
    assert curd_item["per_100g"]["energy_kcal"] == 98.0
    assert curd_item["is_user_corrected"] is True

    # The accepted food was added to the personal cache.
    search_again = client.get("/api/foods/search", params={"q": "curd"}).json()["items"]
    assert any(item["source"] == "personal" for item in search_again)


def test_patch_validates_new_item_and_confirms(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    bad = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": "new", "grams": 100}]},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad.status_code == 400
    missing = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": "new", "name": "X", "grams": 100, "food_id": "nope"}]},
        headers={"X-CSRF-Token": csrf},
    )
    assert missing.status_code == 404


def test_today_and_list(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    today = client.get("/api/meals/today", params={"tz": "Asia/Kolkata"})
    assert today.status_code == 200
    body = today.json()
    summary = next(meal for meal in body["meals"] if meal["id"] == meal_id)
    assert summary["status"] == "review"
    assert summary["item_count"] >= 1
    assert summary["totals_range"]["kcal"][0] <= summary["totals"]["kcal"]
    # A draft is visible but does not move the day's total before the review gate.
    assert body["totals"]["kcal"] == 0
    saved = client.patch(
        f"/api/meals/{meal_id}",
        json={"status": "saved"},
        headers={"X-CSRF-Token": csrf},
    )
    assert saved.status_code == 200, saved.text
    body = client.get("/api/meals/today", params={"tz": "Asia/Kolkata"}).json()
    assert body["totals"]["kcal"] > 0
    assert body["totals_range"]["kcal"][0] <= body["totals"]["kcal"]
    listed = client.get("/api/meals", params={"limit": 10}).json()["meals"]
    assert listed[0]["id"] == meal_id
    assert listed[0]["photo_url"].startswith("/api/photos/")
    assert listed[0]["totals_range"]["kcal"][1] >= listed[0]["totals"]["kcal"]


def test_repeat_meal_copies_items_without_photos_or_provider_call(
    client: TestClient,
) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    source_id = analyzed["response"].json()["meal_id"]
    source = meal_for(client, source_id)

    response = client.post(
        f"/api/meals/{source_id}/repeat",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201, response.text
    repeated = response.json()
    assert repeated["id"] != source_id
    assert repeated["status"] == "review"
    assert repeated["title"] == source["title"]
    assert len(repeated["items"]) == len(source["items"])
    assert repeated["totals"]["kcal"] == source["totals"]["kcal"]
    assert repeated["photos"] == []
    assert repeated["cost_usd"] == 0
    assert repeated["provider"] is None
    for item in repeated["items"]:
        assert item["grams"] > 0
        assert item["per_100g"]

    # The original still owns its photos and is unchanged.
    assert len(meal_for(client, source_id)["items"]) == len(source["items"])
    assert len(meal_for(client, source_id)["photos"]) == len(source["photos"])

    # Repeating a saved meal is a one-tap log, not another review draft.
    client.patch(
        f"/api/meals/{source_id}",
        json={"items": []},
        headers={"X-CSRF-Token": csrf},
    )
    saved_source = meal_for(client, source_id)
    assert saved_source["status"] == "saved"
    saved_repeat = client.post(
        f"/api/meals/{source_id}/repeat",
        json={},
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert saved_repeat["status"] == "saved"
    assert saved_repeat["totals"]["kcal"] == saved_source["totals"]["kcal"]


def test_repeat_meal_needs_csrf_and_rejects_unknown_meal(
    client: TestClient,
) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    assert client.post(f"/api/meals/{meal_id}/repeat", json={}).status_code == 403
    missing = client.post(
        "/api/meals/meal_missing/repeat",
        json={},
        headers={"X-CSRF-Token": csrf},
    )
    assert missing.status_code == 404


def test_delete_meal_soft_deletes_and_purges_children(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    job_id = analyzed["response"].json()["job_id"]
    response = client.delete(f"/api/meals/{meal_id}", headers={"X-CSRF-Token": csrf})
    assert response.status_code == 200
    assert client.get(f"/api/meals/{meal_id}").status_code == 404
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.get("/api/meals").json()["meals"] == []


def test_patch_requires_csrf(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    response = client.patch(f"/api/meals/{meal_id}", json={"oil_level": "rich"})
    assert response.status_code == 403


def test_profile_and_kitchenware_roundtrip(client: TestClient) -> None:
    csrf = login(client)
    profile = client.get("/api/profile")
    assert profile.status_code == 200
    assert profile.json()["units"] == "metric"
    updated = client.patch(
        "/api/profile",
        json={"oil_default": "rich", "hide_calories": True, "units": "imperial"},
        headers={"X-CSRF-Token": csrf},
    )
    assert updated.status_code == 200
    assert updated.json()["oil_default"] == "rich"
    assert updated.json()["hide_calories"] is True

    kitchenware = client.get("/api/profile/kitchenware").json()
    assert kitchenware["items"]
    assert kitchenware["defaults"]["katori_id"] != kitchenware["defaults"]["bowl_id"]
    items = kitchenware["items"]
    items[0]["label"] = "My plate"
    items[0]["diameter_cm"] = 27.0
    replaced = client.put(
        "/api/profile/kitchenware",
        json={"items": items},
        headers={"X-CSRF-Token": csrf},
    )
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["items"][0]["label"] == "My plate"
    assert replaced.json()["version"] >= 2


def test_personal_food_create_and_search(client: TestClient) -> None:
    csrf = login(client)
    response = client.post(
        "/api/foods/personal",
        json={
            "name": "Maa's dal",
            "per_100g": {
                "energy_kcal": 105,
                "protein_g": 5,
                "carb_g": 13,
                "fat_g": 3.5,
                "fiber_g": 3,
                "sugar_g": 1,
                "sodium_mg": 200,
                "sat_fat_g": 0.5,
                "trans_fat_g": 0,
            },
            "portion": {"serving_grams": 170, "oil_basis": "included"},
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 201, response.text
    food = response.json()
    assert food["source"] == "user"
    assert food["use_count"] == 0
    search = client.get("/api/foods/search", params={"q": "dal"})
    assert search.status_code == 200
    assert any(item["id"] == food["id"] for item in search.json()["items"])


def test_patch_is_rejected_while_processing(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    settings = client.app.state.settings
    with database.transaction(settings) as conn:
        conn.execute(
            "UPDATE meals SET status = 'processing' WHERE id = ?", (meal_id,)
        )
    response = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": []},
        headers={"X-CSRF-Token": csrf},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_list_pagination_reports_has_more(client: TestClient) -> None:
    csrf = login(client)
    for _ in range(3):
        analyze_meal(client, csrf)
    first = client.get("/api/meals", params={"limit": 2, "offset": 0}).json()
    assert len(first["meals"]) == 2
    assert first["has_more"] is True
    second = client.get("/api/meals", params={"limit": 2, "offset": 2}).json()
    assert len(second["meals"]) == 1
    assert second["has_more"] is False
    assert {meal["id"] for meal in first["meals"]}.isdisjoint(
        {meal["id"] for meal in second["meals"]}
    )


def test_repeat_then_note_patch_preserves_rich_oil_delta(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf, oil_level="rich")
    source_id = analyzed["response"].json()["meal_id"]
    repeated = client.post(
        f"/api/meals/{source_id}/repeat",
        json={},
        headers={"X-CSRF-Token": csrf},
    ).json()
    patched = client.patch(
        f"/api/meals/{repeated['id']}",
        json={"note": "edited after repeat"},
        headers={"X-CSRF-Token": csrf},
    ).json()
    before_oil = sum(item["oil_delta_g"] for item in repeated["items"])
    after_oil = sum(item["oil_delta_g"] for item in patched["items"])
    assert after_oil == pytest.approx(before_oil, abs=0.05)
    assert patched["totals"]["kcal"] == pytest.approx(
        repeated["totals"]["kcal"], abs=0.2
    )


def test_reanalyze_rejects_saved_and_processing_meals(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    client.patch(
        f"/api/meals/{meal_id}",
        json={"items": []},
        headers={"X-CSRF-Token": csrf},
    )
    saved = client.post(
        f"/api/meals/{meal_id}/reanalyze",
        headers={"X-CSRF-Token": csrf},
    )
    assert saved.status_code == 409

    other = analyze_meal(client, csrf)["response"].json()["meal_id"]
    settings = client.app.state.settings
    with database.transaction(settings) as conn:
        conn.execute("UPDATE meals SET status = 'processing' WHERE id = ?", (other,))
    processing = client.post(
        f"/api/meals/{other}/reanalyze",
        headers={"X-CSRF-Token": csrf},
    )
    assert processing.status_code == 409
