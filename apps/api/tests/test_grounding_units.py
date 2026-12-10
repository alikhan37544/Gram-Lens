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


def test_parenthetical_vlm_names_still_match_seed_recipes() -> None:
    from app.stages.stage2_grounding import LOW_SCORE, score_candidate

    dal = {
        "canonical_name": "dal (lentil curry)",
        "state": "cooked",
        "preparation": "unknown",
    }
    dal_tadka = {
        "name": "Dal tadka",
        "source": "gramlens_curated",
        "kind": "recipe",
        "state": "cooked",
        "aliases": ["dal", "daal"],
    }
    roti = {
        "canonical_name": "roti (whole-wheat flatbread)",
        "state": "cooked",
        "preparation": "unknown",
    }
    roti_candidate = {
        "name": "Roti (chapati)",
        "source": "gramlens_curated",
        "kind": "recipe",
        "state": "cooked",
        "aliases": ["roti", "chapati"],
    }
    assert score_candidate(dal, dal_tadka) >= LOW_SCORE
    assert score_candidate(roti, roti_candidate) >= LOW_SCORE


def test_parenthetical_can_still_distinguish_variants() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {"canonical_name": "milk (toned)", "state": "liquid"}
    toned = {"name": "Toned milk", "source": "gramlens_curated", "kind": "food"}
    full = {"name": "Whole milk", "source": "gramlens_curated", "kind": "food"}
    assert score_candidate(item, toned) > score_candidate(item, full)


def test_shape_words_and_plurals_do_not_block_a_match() -> None:
    from app.stages.stage2_grounding import score_candidate

    watermelon = {
        "name": "Watermelon",
        "source": "usda",
        "kind": "food",
        "aliases": ["watermelons", "watermelon cubes"],
    }
    tomato = {
        "name": "Tomato",
        "source": "gramlens_curated",
        "kind": "food",
        "aliases": ["tomatoes", "cherry tomatoes"],
    }
    pepper = {
        "name": "Bell pepper",
        "source": "usda",
        "kind": "food",
        "aliases": ["green bell pepper", "capsicum"],
    }
    assert score_candidate({"canonical_name": "watermelon, cubed"}, watermelon) == 1.0
    assert score_candidate({"canonical_name": "cherry tomatoes"}, tomato) == 1.0
    # Alias hits are intentionally capped just below a record's own name, so
    # this is a very strong match rather than a perfect 1.0.
    assert score_candidate({"canonical_name": "green bell pepper, sliced"}, pepper) >= 0.95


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


def test_parenthetical_alias_can_carry_a_verbose_vlm_name() -> None:
    from app.stages.stage2_grounding import LOW_SCORE, score_candidate

    candidate = {
        "name": "Baingan sabzi (brinjal)",
        "source": "gramlens_curated",
        "kind": "recipe",
        "state": "cooked",
        "aliases": ["baingan mirch sabzi", "brinjal sabzi"],
    }
    item = {
        "canonical_name": "eggplant and green pepper masala (baingan-mirch sabzi)",
        "state": "cooked",
    }
    assert score_candidate(item, candidate) >= LOW_SCORE


def test_local_name_can_disambiguate_a_generic_canonical_name() -> None:
    from app.stages.stage2_grounding import score_candidate

    white = {
        "name": "White bread",
        "source": "usda",
        "kind": "food",
        "aliases": ["bread", "white bread"],
    }
    whole = {
        "name": "Whole-wheat bread",
        "source": "usda",
        "kind": "food",
        "aliases": ["bread", "whole wheat bread"],
    }
    item = {
        "canonical_name": "bread",
        "local_names": ["whole wheat bread"],
        "state": "cooked",
        "preparation": "unknown",
    }
    assert score_candidate(item, whole) > score_candidate(item, white)
