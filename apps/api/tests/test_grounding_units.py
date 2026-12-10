"""Grounding unit-resolution regressions."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.db.repo import PRESET_KITCHENWARE
from app.stages.stage2_grounding import _kitchenware_match


def test_katori_resolves_to_150ml_not_the_300ml_bowl() -> None:
    found = _kitchenware_match(
        PRESET_KITCHENWARE, ["katori_steel_150"], "katori"
    )
    assert found is not None
    assert found["id"] == "katori_steel_150"
    assert found["volume_ml"] == 150.0


def test_bowl_still_resolves_to_the_bowl() -> None:
    found = _kitchenware_match(
        PRESET_KITCHENWARE, ["bowl_ceramic_300"], "bowl"
    )
    assert found is not None
    assert found["id"] == "bowl_ceramic_300"


def test_no_selected_vessel_does_not_invent_one() -> None:
    # The VLM often says "cup" for a handful of fruit.  Without a user-selected
    # vessel, there is no volume evidence; fall back to the visual mass.
    assert _kitchenware_match(PRESET_KITCHENWARE, [], "cup") is None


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


class _FakeNutrition:
    def density_for(self, name: str) -> tuple[float, bool, str]:
        return 0.9, True, "generic category"


def test_no_selected_vessel_keeps_the_visual_mass() -> None:
    from app.stages.stage2_grounding import _resolve_mass

    item = {
        "canonical_name": "cantaloupe",
        "grams": 120.0,
        "grams_range": [80.0, 170.0],
        "unit_hint": "cup",
        "count": 14,
        "eaten_fraction": 1.0,
        "evidence": "About 14 cubes.",
    }
    mass = _resolve_mass(
        stage1={},
        item=item,
        metadata={},
        kitchenware=PRESET_KITCHENWARE,
        nutrition=_FakeNutrition(),
        used_manual=set(),
    )
    assert mass["grams"] == 120.0
    assert mass["grams_source"] == "vlm"


def test_cube_count_is_not_multiplied_by_a_glass_volume() -> None:
    from app.stages.stage2_grounding import _resolve_mass

    item = {
        "canonical_name": "cantaloupe",
        "grams": 120.0,
        "grams_range": [80.0, 170.0],
        "unit_hint": "cup",
        "count": 14,
        "eaten_fraction": 1.0,
        "evidence": "About 14 cubes.",
    }
    mass = _resolve_mass(
        stage1={},
        item=item,
        metadata={"kitchenware_ids": ["glass_250"]},
        kitchenware=PRESET_KITCHENWARE,
        nutrition=_FakeNutrition(),
        used_manual=set(),
    )
    assert mass["grams"] < 500.0
    assert mass["grams_source"] == "kitchenware"


def test_vessel_volume_conflict_falls_back_to_visual_mass() -> None:
    from app.stages.stage2_grounding import _resolve_mass

    item = {
        "canonical_name": "cantaloupe",
        "grams": 20.0,
        "grams_range": [10.0, 30.0],
        "unit_hint": "katori",
        "count": 1,
        "eaten_fraction": 1.0,
        "evidence": "A few cubes.",
    }
    mass = _resolve_mass(
        stage1={},
        item=item,
        metadata={"kitchenware_ids": ["katori_steel_150"]},
        kitchenware=PRESET_KITCHENWARE,
        nutrition=_FakeNutrition(),
        used_manual=set(),
    )
    assert mass["grams"] == 20.0
    assert mass["grams_source"] == "vlm"
    assert "portion_conflict" in mass["flags"]


def test_chicken_beats_meatless_even_when_vlm_guesses_sauteed() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {
        "canonical_name": "chicken",
        "state": "cooked",
        "preparation": "sauteed",
    }
    real = {
        "name": "Chicken breast",
        "source": "usda",
        "kind": "food",
        "state": "cooked",
        "preparation": "roasted",
        "confidence": 0.95,
        "aliases": ["chicken", "cooked chicken breast"],
    }
    meatless = {
        "name": "Chicken, meatless",
        "source": "usda",
        "kind": "food",
        "state": None,
        "preparation": None,
        "confidence": 0.92,
        "aliases": ["chicken"],
    }
    assert score_candidate(item, real) > score_candidate(item, meatless)


def test_raw_fruit_beats_juice_when_vlm_guesses_sauteed() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {
        "canonical_name": "watermelon",
        "state": "raw",
        "preparation": "sauteed",
    }
    raw = {
        "name": "Watermelon",
        "source": "usda",
        "kind": "food",
        "state": "raw",
        "preparation": "raw",
        "confidence": 1.0,
        "aliases": [],
    }
    juice = {
        "name": "Watermelon juice, 100%",
        "source": "usda",
        "kind": "food",
        "state": None,
        "preparation": None,
        "confidence": 1.0,
        "aliases": [],
    }
    assert score_candidate(item, raw) > score_candidate(item, juice)


def test_composite_dish_does_not_beat_cooked_greens() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {
        "canonical_name": "cooked leafy greens",
        "state": "cooked",
        "preparation": "steamed",
    }
    greens = {
        "name": "Greens, fresh, cooked, no added fat",
        "source": "usda",
        "kind": "food",
        "state": "cooked",
        "preparation": "cooked",
        "confidence": 0.9,
        "aliases": ["cooked greens", "greens"],
    }
    composite = {
        "name": (
            "Beef, rice, and vegetables excluding carrots, broccoli, "
            "and dark-green leafy; gravy"
        ),
        "source": "usda",
        "kind": "food",
        "state": "cooked",
        "preparation": "cooked",
        "confidence": 0.9,
        "aliases": ["dark-green leafy", "greens"],
    }
    assert score_candidate(item, greens) > score_candidate(item, composite)


def test_plural_retrieval_variant() -> None:
    from app.stages.stage2_grounding import _plural_query

    assert _plural_query("blackberry") == "blackberries"
    assert _plural_query("raspberry") == "raspberries"
    assert _plural_query("tomato") == "tomatoes"


def test_bhurji_alias_prefers_scrambled_egg() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {
        "canonical_name": "egg bhurji",
        "state": "cooked",
        "preparation": "boiled",
    }
    scrambled = {
        "name": "Scrambled eggs",
        "source": "usda",
        "kind": "food",
        "state": "cooked",
        "preparation": "scrambled",
        "confidence": 0.95,
        "aliases": ["scrambled egg", "anda bhurji", "bhurji"],
    }
    boiled = {
        "name": "Boiled egg",
        "source": "gramlens_curated",
        "kind": "food",
        "state": "cooked",
        "preparation": "boiled",
        "confidence": 0.95,
        "aliases": ["egg", "anda", "boiled egg"],
    }
    assert score_candidate(item, scrambled) > score_candidate(item, boiled)


def test_beetroot_alias_matches_beets() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {
        "canonical_name": "beetroot, cooked, diced",
        "state": "cooked",
        "preparation": "cooked",
    }
    beets = {
        "name": "Beets, cooked, boiled, drained",
        "source": "usda",
        "kind": "food",
        "state": "cooked",
        "preparation": "boiled",
        "confidence": 0.9,
        "aliases": ["beets", "beet", "cooked beets"],
    }
    assert score_candidate(item, beets) is not None
    assert score_candidate(item, beets) > 0.8


def test_cooked_beetroot_prefers_cooked_beets() -> None:
    from app.stages.stage2_grounding import score_candidate

    item = {
        "canonical_name": "beetroot, cooked, diced",
        "state": "cooked",
        "preparation": "cooked",
    }
    base = {
        "source": "usda",
        "kind": "food",
        "confidence": 0.9,
        "aliases": ["beets", "beet"],
    }
    raw = {**base, "name": "Beets, raw", "state": "raw", "preparation": "raw"}
    cooked = {
        **base,
        "name": "Beets, cooked, boiled, drained",
        "state": "cooked",
        "preparation": "boiled",
    }
    assert score_candidate(item, cooked) > score_candidate(item, raw)
