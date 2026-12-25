"""Meal categories, per-item helpings, verbal summary, and quieter warnings."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from tests.conftest import login
from tests.helpers import analyze_meal, meal_for


@pytest.mark.parametrize(
    ("eaten_at", "expected"),
    [
        ("2026-12-25T08:30:00+05:30", "breakfast"),
        ("2026-12-25T13:00:00+05:30", "lunch"),
        ("2026-12-25T17:30:00+05:30", "snack"),
        ("2026-12-25T20:30:00+05:30", "dinner"),
        ("2026-12-25T02:00:00+05:30", "snack"),
        # Browsers/Android send UTC ISO strings; the hour must be read in IST.
        ("2026-12-25T02:30:00Z", "breakfast"),
        ("2026-12-25T09:00:00Z", "lunch"),
        ("2026-12-25T14:00:00Z", "dinner"),
        ("2026-12-25T18:30:00Z", "snack"),
    ],
)
def test_meal_category_is_inferred_from_local_time(
    client: TestClient, eaten_at: str, expected: str
) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf, eaten_at=eaten_at)
    assert analyzed["response"].status_code == 202, analyzed["response"].text
    meal = meal_for(client, analyzed["response"].json()["meal_id"])
    assert meal["meal_category"] == expected
    assert meal["eaten_at"].endswith("+05:30")


def test_meal_category_can_be_chosen_and_patched(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(
        client,
        csrf,
        eaten_at="2026-12-25T08:30:00+05:30",
        meal_category="snack",
    )
    assert analyzed["response"].status_code == 202, analyzed["response"].text
    meal_id = analyzed["response"].json()["meal_id"]
    meal = meal_for(client, meal_id)
    assert meal["meal_category"] == "snack"

    patched = client.patch(
        f"/api/meals/{meal_id}",
        json={"meal_category": "dinner"},
        headers={"X-CSRF-Token": csrf},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["meal_category"] == "dinner"
    assert meal_for(client, meal_id)["meal_category"] == "dinner"

    invalid = client.patch(
        f"/api/meals/{meal_id}",
        json={"meal_category": "brunch"},
        headers={"X-CSRF-Token": csrf},
    )
    assert invalid.status_code in (400, 422)

    dinner_meals = client.get(
        "/api/meals", params={"meal_category": "dinner"}
    ).json()["meals"]
    assert [entry["id"] for entry in dinner_meals] == [meal_id]
    breakfast_meals = client.get(
        "/api/meals", params={"meal_category": "breakfast"}
    ).json()["meals"]
    assert breakfast_meals == []


def test_helpings_scale_grams_oil_and_totals(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf, oil_level="rich")
    meal_id = analyzed["response"].json()["meal_id"]
    original = meal_for(client, meal_id)
    item = original["items"][0]
    assert item["helpings"] == 1.0
    assert item["grams_per_helping"] == item["grams"]
    original_kcal = item["kcal"]
    original_oil = item["oil_delta_g"]

    doubled = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": item["id"], "helpings": 2}]},
        headers={"X-CSRF-Token": csrf},
    )
    assert doubled.status_code == 200, doubled.text
    doubled_item = next(
        row for row in doubled.json()["items"] if row["id"] == item["id"]
    )
    assert doubled_item["helpings"] == 2.0
    assert doubled_item["grams"] == pytest.approx(item["grams"] * 2, abs=0.2)
    assert doubled_item["grams_per_helping"] == pytest.approx(
        item["grams_per_helping"], abs=0.2
    )
    # The original uncertainty range scales with the helpings; it is not
    # narrowed to ±10% just because the client preview scaled grams too.
    assert doubled_item["grams_range"][0] == pytest.approx(
        item["grams_range"][0] * 2, abs=0.5
    )
    assert doubled_item["grams_range"][1] == pytest.approx(
        item["grams_range"][1] * 2, abs=0.5
    )
    assert doubled_item["kcal"] == pytest.approx(original_kcal * 2, rel=0.03)
    if original_oil > 0.01:
        assert doubled_item["oil_delta_g"] == pytest.approx(original_oil * 2, abs=0.2)

    halved = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": item["id"], "helpings": 0.5}]},
        headers={"X-CSRF-Token": csrf},
    )
    assert halved.status_code == 200, halved.text
    halved_item = next(
        row for row in halved.json()["items"] if row["id"] == item["id"]
    )
    assert halved_item["helpings"] == 0.5
    assert halved_item["grams"] == pytest.approx(item["grams"] * 0.5, abs=0.2)

    explicit = client.patch(
        f"/api/meals/{meal_id}",
        json={
            "items": [
                {"id": item["id"], "grams": 300, "helpings": 3},
                {
                    "id": "new",
                    "name": "Curd",
                    "grams": 200,
                    "helpings": 2,
                    "food_id": "food:curd",
                },
            ]
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert explicit.status_code == 200, explicit.text
    rows = explicit.json()["items"]
    updated = next(row for row in rows if row["id"] == item["id"])
    assert updated["grams"] == 300
    assert updated["helpings"] == 3
    assert updated["grams_per_helping"] == 100
    curd = next(row for row in rows if row["name"] == "Curd")
    assert curd["helpings"] == 2
    assert curd["grams_per_helping"] == 100

    invalid = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": item["id"], "helpings": 0}]},
        headers={"X-CSRF-Token": csrf},
    )
    assert invalid.status_code in (400, 422)


def test_proportional_grams_and_helpings_keep_range(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    item = meal_for(client, meal_id)["items"][0]
    low, high = item["grams_range"]

    scalable = client.patch(
        f"/api/meals/{meal_id}",
        json={
            "items": [
                {
                    "id": item["id"],
                    "grams": round(item["grams"] * 2, 1),
                    "helpings": 2,
                }
            ]
        },
        headers={"X-CSRF-Token": csrf},
    )
    assert scalable.status_code == 200, scalable.text
    row = next(entry for entry in scalable.json()["items"] if entry["id"] == item["id"])
    assert row["grams_range"][0] == pytest.approx(low * 2, abs=0.5)
    assert row["grams_range"][1] == pytest.approx(high * 2, abs=0.5)

    manual = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": item["id"], "grams": 100, "helpings": 2}]},
        headers={"X-CSRF-Token": csrf},
    )
    assert manual.status_code == 200, manual.text
    row = next(entry for entry in manual.json()["items"] if entry["id"] == item["id"])
    assert row["grams_range"] == [90.0, 110.0]


def test_warning_filter_drops_boilerplate_but_keeps_genuine_conflict() -> None:
    from app.serializers import _warnings

    conflict = (
        "Kitchenware volume and the visual mass estimate disagree; "
        "keeping the visual estimate."
    )
    meal = {
        "initial_prediction_json": json.dumps(
            {
                "grounding": {
                    "warnings": [
                        "Oil is estimated. Adjust if the dish was richer or lighter.",
                        conflict,
                        'No exact local record for foo; using the closest bread match, "Roti".',
                    ]
                },
                "stage3": {
                    "warnings": [
                        "Published energy does not match 4P+4C+9F; the published value is shown.",
                    ]
                },
            }
        )
    }
    assert _warnings(meal) == [conflict]


def test_verbal_summary_and_quiet_warnings(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf)
    meal_id = analyzed["response"].json()["meal_id"]
    meal = meal_for(client, meal_id)
    assert "Dal tadka" in meal["summary"]
    assert "Cooked rice" in meal["summary"]
    assert "Roti" in meal["summary"]
    # Internal eval warnings remain in the trace, but the public response does
    # not repeat "synthetic mock fixture" or oil estimate boilerplate.
    assert meal["warnings"] == []

    rice = next(item for item in meal["items"] if "rice" in item["name"].lower())
    patched = client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": rice["id"], "helpings": 2}]},
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert "2 helpings of" in patched["summary"]

    listed = next(
        entry
        for entry in client.get("/api/meals").json()["meals"]
        if entry["id"] == meal_id
    )
    assert "2 helpings of" in listed["summary"]
    assert listed["meal_category"] == patched["meal_category"]
    today = client.get("/api/meals/today", params={"tz": "Asia/Kolkata"}).json()
    today_entry = next(entry for entry in today["meals"] if entry["id"] == meal_id)
    assert "2 helpings of" in today_entry["summary"]


def test_repeat_preserves_helpings_and_infers_category(client: TestClient) -> None:
    csrf = login(client)
    analyzed = analyze_meal(client, csrf, eaten_at="2026-12-25T13:00:00+05:30")
    meal_id = analyzed["response"].json()["meal_id"]
    meal = meal_for(client, meal_id)
    assert meal["meal_category"] == "lunch"
    item = meal["items"][0]
    client.patch(
        f"/api/meals/{meal_id}",
        json={"items": [{"id": item["id"], "helpings": 2}]},
        headers={"X-CSRF-Token": csrf},
    )

    repeated = client.post(
        f"/api/meals/{meal_id}/repeat",
        json={"eaten_at": "2026-12-25T20:00:00+05:30"},
        headers={"X-CSRF-Token": csrf},
    )
    assert repeated.status_code == 201, repeated.text
    copy = repeated.json()
    assert copy["meal_category"] == "dinner"
    copied_item = next(row for row in copy["items"] if row["name"] == item["name"])
    assert copied_item["helpings"] == 2
    assert "2 helpings of" in copy["summary"]

    explicit = client.post(
        f"/api/meals/{meal_id}/repeat",
        json={"eaten_at": "2026-12-25T20:00:00+05:30", "meal_category": "snack"},
        headers={"X-CSRF-Token": csrf},
    ).json()
    assert explicit["meal_category"] == "snack"
