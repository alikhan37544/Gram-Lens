"""Grounding unit-resolution regressions."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.db.repo import PRESET_KITCHENWARE
from app.stages.stage2_grounding import _kitchenware_match


def test_katori_resolves_to_150ml_not_the_300ml_bowl() -> None:
    found = _kitchenware_match(PRESET_KITCHENWARE, [], "katori")
    assert found is not None
    assert found["id"] == "katori_steel_150"
    assert found["volume_ml"] == 150.0


def test_bowl_still_resolves_to_the_bowl() -> None:
    found = _kitchenware_match(PRESET_KITCHENWARE, [], "bowl")
    assert found is not None
    assert found["id"] == "bowl_ceramic_300"


def test_exact_food_beats_composite_with_matching_token() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {"canonical_name": "milk", "state": "cooked", "preparation": "unknown"}
    milk = {
        "name": "Whole cow milk (3.5% fat)",
        "source": "gramlens_curated",
        "kind": "food",
        "state": "liquid",
        "aliases": ["milk", "doodh", "whole milk"],
    }
    chai = {
        "name": "Chai (milk tea with sugar)",
        "source": "gramlens_curated",
        "kind": "recipe",
        "state": "cooked",
    }
    assert score_candidate(item, milk) > score_candidate(item, chai)


def test_per_serving_label_can_derive_serving_size_from_net_weight() -> None:
    from app.stages.stage2_grounding import _label_per_100g

    macros = _label_per_100g(
        {
            "net_weight_g": 120.0,
            "serving_size_g": None,
            "servings_per_pack": 2.0,
            "per_serving": {"energy_kcal": 120.0, "protein_g": 4.0},
        }
    )
    assert macros is not None
    assert macros["energy_kcal"] == pytest.approx(200.0)
    assert macros["protein_g"] == pytest.approx(6.666, abs=0.01)


def test_scale_units_and_tare_are_normalized() -> None:
    from app.stages.stage2_grounding import _scale_grams

    assert _scale_grams({"value": 0.25, "unit": "kg", "grams": 0.25}) == 250
    assert _scale_grams({"value": 4, "unit": "oz", "grams": 4}) == pytest.approx(113.398)
    assert _scale_grams({"value": 55, "unit": "g", "grams": 55, "tare": True}) is None
    assert _scale_grams({"value": None, "unit": "unknown", "grams": 180}) == 180


def test_density_prefers_the_seed_row_over_the_generic_token() -> None:
    from app.db.nutrition import NutritionDB

    nutrition = NutritionDB(Path("data/nutrition.db"))
    density, estimated, basis = nutrition.density_for("cooked rice")
    assert density == pytest.approx(0.78)
    assert estimated is False
    assert "measured" in basis
