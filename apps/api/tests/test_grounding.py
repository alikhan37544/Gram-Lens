"""Grounding router: personal → recipe → food → unresolved, and mass priority."""

from __future__ import annotations

from typing import Any

import pytest
from app.config import Settings
from app.db import database, repo
from app.stages.stage2_grounding import run_stage2
from app.utils import new_id, utc_now_iso

from tests.conftest import TEST_HASH


def stage1_item(
    temp_id: str,
    name: str,
    *,
    grams: float = 150,
    **overrides: Any,
) -> dict[str, Any]:
    value = {
        "temp_id": temp_id,
        "canonical_name": name,
        "local_names": [],
        "brand": None,
        "state": "cooked",
        "preparation": "boiled",
        "gravy": "semi_gravy",
        "count": 1,
        "unit_hint": "katori",
        "grams": grams,
        "grams_range": [grams * 0.85, grams * 1.15],
        "visible_fraction": 1.0,
        "eaten_fraction": 1.0,
        "label_id": None,
        "scale_reading_id": None,
        "photo_ids": ["p1"],
        "hidden_ingredients": [],
        "lookup_strategy": "recipe",
        "confidence": 0.8,
        "evidence": "fixture",
        "box_norm": None,
    }
    value.update(overrides)
    return value


def stage1_payload(items: list[dict[str, Any]], **overrides: Any) -> dict[str, Any]:
    value = {
        "schema_version": "1.0",
        "meal": {
            "title": "Test meal",
            "cuisine_guess": "Indian",
            "eating_context": "home",
            "note_used": None,
        },
        "photos": [
            {
                "photo_id": "p1",
                "role": "top_down",
                "quality": {"blur": "low", "glare": "none", "framing": "ok"},
                "observations": "fixture",
            }
        ],
        "scale_readings": [],
        "sequence": [],
        "reference_anchor": {
            "type": "kitchenware",
            "kitchenware_id": "katori_steel_150",
            "known_dimension_cm": 9.0,
            "known_volume_ml": 150.0,
            "confidence": 0.8,
            "notes": "fixture",
        },
        "label_ocr": [],
        "items": items,
        "leftovers": {"present": False, "fraction_eaten": None, "notes": ""},
        "ambiguities": [],
        "warnings": [],
    }
    value.update(overrides)
    return value


def seed_meal(settings: Settings) -> tuple[dict, dict]:
    database.init_db(settings)
    with database.transaction(settings) as conn:
        user = repo.first_user(conn)
        if user is None:
            user = repo.create_user(
                conn,
                user_id="user_test",
                email=None,
                password_hash=TEST_HASH,
                timezone="Asia/Kolkata",
            )
        repo.ensure_profile(conn, user["id"])
        repo.ensure_kitchenware_defaults(conn, user["id"])
        meal_id = new_id("meal")
        meal = repo.create_meal(
            conn,
            {
                "id": meal_id,
                "user_id": user["id"],
                "eaten_at": utc_now_iso(),
                "local_date": "2026-12-06",
                "status": "processing",
            },
        )
    return user, meal


def test_personal_cache_wins(settings: Settings) -> None:
    user, meal = seed_meal(settings)
    with database.transaction(settings) as conn:
        repo.upsert_personal_food(
            conn,
            user["id"],
            display_name="Dal tadka",
            per_100g={
                "energy_kcal": 90.0,
                "protein_g": 5.0,
                "carb_g": 12.0,
                "fat_g": 2.0,
                "fiber_g": 3.0,
                "sugar_g": 1.0,
                "sodium_mg": 200.0,
                "sat_fat_g": 0.5,
                "trans_fat_g": 0.0,
            },
            portion={"oil_basis": "included", "baseline_oil_g_per_100g": 2.0},
            source="user",
        )
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1_payload([stage1_item("i1", "dal tadka")]),
            metadata={},
            kitchenware=kitchenware,
        )
    item = result["items"][0]
    assert item["source"] == "personal"
    assert item["per_100g"]["energy_kcal"] == 90.0
    assert item["oil_basis"] == "included"
    with database.read_connection(settings) as conn:
        traces = repo.list_grounding_traces(conn, meal["id"])
    assert len(traces) == 1
    assert traces[0]["tier"] == "personal"


def test_recipe_match_and_unresolved(settings: Settings) -> None:
    user, meal = seed_meal(settings)
    with database.transaction(settings) as conn:
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1_payload(
                [
                    stage1_item("i1", "cooked rice", gravy="dry"),
                    stage1_item("i2", "zorp mystery food"),
                ]
            ),
            metadata={},
            kitchenware=kitchenware,
        )
    rice, mystery = result["items"]
    assert rice["source"] == "gramlens_curated"
    assert rice["source_id"] == "recipe:cooked_rice"
    assert rice["per_100g"]["energy_kcal"] == 130.0
    assert mystery["source"] == "none"
    assert mystery["per_100g"] is None
    assert "unresolved" in mystery["flags"]
    assert any("No confident local match" in warning for warning in result["warnings"])


def test_bread_and_eggs_match_common_names(settings: Settings) -> None:
    """The reported failure: a real bread/egg photo must ground without exact
    database names or manual re-entry."""

    user, meal = seed_meal(settings)
    with database.transaction(settings) as conn:
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1_payload(
                [
                    stage1_item("i1", "whole wheat bread", gravy="none"),
                    stage1_item("i2", "bread", gravy="none"),
                    stage1_item("i3", "eggs", gravy="none"),
                ]
            ),
            metadata={},
            kitchenware=kitchenware,
        )
    whole_wheat, bread, eggs = result["items"]
    assert whole_wheat["source"] == "usda"
    assert whole_wheat["matched_name"] == "Whole-wheat bread"
    assert whole_wheat["per_100g"]["energy_kcal"] == 250.0
    assert "unresolved" not in whole_wheat["flags"]
    assert bread["matched_name"] == "Whole-wheat bread"
    assert "unresolved" not in bread["flags"]
    assert eggs["source"] == "gramlens_curated"
    assert eggs["matched_name"] == "Boiled egg"
    assert "unresolved" not in eggs["flags"]


def test_category_fallback_is_flagged_not_omitted(settings: Settings) -> None:
    user, meal = seed_meal(settings)
    with database.transaction(settings) as conn:
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1_payload(
                [stage1_item("i1", "sourdough loaf", gravy="none")]
            ),
            metadata={},
            kitchenware=kitchenware,
        )
    item = result["items"][0]
    assert item["source"] == "usda"
    assert item["matched_name"] == "Whole-wheat bread"
    assert item["per_100g"] is not None
    assert "approximate_match" in item["flags"]
    assert "confirm_match" in item["flags"]
    assert "unresolved" not in item["flags"]
    assert any("closest bread" in warning for warning in result["warnings"])


def test_brand_never_invented(settings: Settings) -> None:
    user, meal = seed_meal(settings)
    with database.transaction(settings) as conn:
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1_payload(
                [stage1_item("i1", "paneer", brand="Imaginary Brand")]
            ),
            metadata={},
            kitchenware=kitchenware,
        )
    item = result["items"][0]
    assert item["source"] == "none"
    assert item["brand"] == "Imaginary Brand"


def test_mass_priority_and_kitchenware(settings: Settings) -> None:
    user, meal = seed_meal(settings)
    stage1 = stage1_payload(
        [
            stage1_item(
                "i1",
                "dal tadka",
                scale_reading_id="r1",
                grams=150,
            ),
            stage1_item("i2", "cooked rice", gravy="dry", grams=140),
            stage1_item("i3", "paneer butter masala", grams=100, unit_hint="katori"),
            stage1_item("i4", "banana", grams=90, label_id="lab1", unit_hint="unknown"),
        ],
        scale_readings=[
            {
                "reading_id": "r1",
                "photo_id": "p1",
                "item_temp_id": "i1",
                "raw_text": "200 g",
                "value": 200.0,
                "unit": "g",
                "grams": 200.0,
                "confidence": 0.99,
                "stable": True,
                "tare": False,
                "tare_reset": False,
                "evidence": "fixture",
            }
        ],
        label_ocr=[
            {
                "label_id": "lab1",
                "item_temp_id": "i4",
                "photo_id": "p1",
                "present": True,
                "product_name": "banana",
                "brand": None,
                "net_weight_g": 118.0,
                "serving_size_g": 118.0,
                "servings_per_pack": 1.0,
                "per_100g": {
                    "energy_kcal": 89.0,
                    "protein_g": 1.1,
                    "carb_g": 22.8,
                    "fat_g": 0.3,
                    "fiber_g": 2.6,
                    "sugar_g": 12.2,
                    "sodium_mg": 1.0,
                    "sat_fat_g": 0.1,
                    "trans_fat_g": 0.0,
                },
                "per_serving": {},
                "energy_basis": "kcal",
                "fraction_eaten": 0.5,
                "confidence": 0.95,
                "raw_text": "118 g",
            }
        ],
    )
    metadata = {
        "manual_weights": [{"temp_id_or_hint": "rice", "grams": 111}],
        "kitchenware_ids": ["katori_steel_150"],
    }
    with database.transaction(settings) as conn:
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1,
            metadata=metadata,
            kitchenware=kitchenware,
        )
    by_id = {item["temp_id"]: item for item in result["items"]}
    assert by_id["i1"]["grams_source"] == "scale"
    assert by_id["i1"]["grams"] == 200.0
    assert by_id["i2"]["grams_source"] == "manual"
    assert by_id["i2"]["grams"] == 111.0
    assert by_id["i3"]["grams_source"] == "kitchenware"
    assert by_id["i3"]["grams"] == pytest.approx(122.4, abs=0.1)
    assert by_id["i4"]["grams_source"] == "label"
    assert by_id["i4"]["grams"] == 118.0
    assert by_id["i4"]["eaten_fraction"] == 0.5


def test_label_nutrition_and_leftovers_are_used(settings: Settings) -> None:
    user, meal = seed_meal(settings)
    stage1 = stage1_payload(
        [stage1_item("i1", "unmatched packaged bar", label_id="lab1")],
        label_ocr=[
            {
                "label_id": "lab1",
                "item_temp_id": "i1",
                "photo_id": "p1",
                "present": True,
                "product_name": "Protein bar",
                "brand": "Test",
                "net_weight_g": 60.0,
                "serving_size_g": 60.0,
                "servings_per_pack": 1.0,
                "per_100g": {
                    "energy_kcal": 400.0,
                    "protein_g": 30.0,
                    "carb_g": 40.0,
                    "fat_g": 12.0,
                    "fiber_g": 8.0,
                    "sugar_g": 5.0,
                    "sodium_mg": 300.0,
                    "sat_fat_g": 3.0,
                    "trans_fat_g": 0.0,
                },
                "per_serving": {},
                "energy_basis": "kcal",
                "fraction_eaten": None,
                "confidence": 0.95,
                "raw_text": "fixture",
            }
        ],
        leftovers={"present": True, "fraction_eaten": 0.8, "notes": "half left"},
    )
    with database.transaction(settings) as conn:
        kitchenware = repo.list_kitchenware(conn, user["id"])
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1,
            metadata={},
            kitchenware=kitchenware,
        )
    item = result["items"][0]
    assert item["source"] == "label"
    assert item["per_100g"]["energy_kcal"] == 400.0
    assert item["eaten_fraction"] == 0.8
    assert "leftover_adjustment" in item["flags"]


def test_nutrition_db_missing_returns_unresolved(settings: Settings) -> None:
    settings = settings.model_copy(update={"nutrition_db_path": settings.data_dir / "missing.db"})
    user, meal = seed_meal(settings)
    with database.transaction(settings) as conn:
        result = run_stage2(
            conn,
            settings,
            user_id=user["id"],
            meal_id=meal["id"],
            stage1=stage1_payload([stage1_item("i1", "dal tadka")]),
            metadata={},
            kitchenware=[],
        )
    assert result["items"][0]["source"] == "none"
    assert result["nutrition_available"] is False
    assert result["db_version"] is None
