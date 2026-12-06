"""Deterministic math and range invariants."""

from __future__ import annotations

import pytest
from app.stages.stage3_math import (
    compute_item,
    compute_meal,
    compute_oil_delta,
    display_kcal,
    effective_grams,
    energy_check,
    oil_target_per_100g,
)


def per100(kcal: float, protein: float, carb: float, fat: float, fiber: float = 0.0,
           sodium: float = 0.0) -> dict[str, float]:
    return {
        "energy_kcal": kcal,
        "protein_g": protein,
        "carb_g": carb,
        "fat_g": fat,
        "fiber_g": fiber,
        "sugar_g": 0.0,
        "sodium_mg": sodium,
        "sat_fat_g": 0.0,
        "trans_fat_g": 0.0,
    }


def item(name: str, grams: float, macros: dict[str, float], **kwargs) -> dict:
    base = {
        "name": name,
        "per_100g": macros,
        "grams": grams,
        "grams_range": [grams * 0.85, grams * 1.15],
        "eaten_fraction": 1.0,
        "source": "gramlens_curated",
        "grams_source": "kitchenware",
        "confidence": 0.82,
        "oil_basis": "included",
        "baseline_oil_g_per_100g": 0.0,
        "gravy": "semi_gravy",
        "flags": [],
    }
    base.update(kwargs)
    return base


def test_effective_grams_and_clamp() -> None:
    assert effective_grams(200, 0.5) == 100
    assert effective_grams(200, 0.0) == 0
    assert effective_grams(200, 1.5) == 200


def test_standard_included_oil_adds_nothing_but_rich_adds_extra() -> None:
    assert compute_oil_delta(
        target_oil_g_per_100g=6, baseline_oil_g_per_100g=4, dish_grams=200,
        oil_basis="included", level="standard",
    ) == 0.0
    assert compute_oil_delta(
        target_oil_g_per_100g=6, baseline_oil_g_per_100g=4, dish_grams=200,
        oil_basis="included", level="rich",
    ) == pytest.approx(4.0)
    # A rich recipe with more baseline oil must never subtract calories.
    assert compute_oil_delta(
        target_oil_g_per_100g=3, baseline_oil_g_per_100g=8, dish_grams=200,
        oil_basis="included", level="rich",
    ) == 0.0


def test_none_basis_never_adds_oil_and_unknown_needs_a_gravy() -> None:
    assert compute_oil_delta(
        target_oil_g_per_100g=5, baseline_oil_g_per_100g=3, dish_grams=100,
        oil_basis="none",
    ) == 0.0
    assert compute_oil_delta(
        target_oil_g_per_100g=5, baseline_oil_g_per_100g=3, dish_grams=100,
        oil_basis="unknown",
    ) == 0.0
    assert compute_oil_delta(
        target_oil_g_per_100g=5, baseline_oil_g_per_100g=3, dish_grams=100,
        oil_basis="unknown", gravy="semi",
    ) == pytest.approx(5.0)
    assert compute_oil_delta(
        target_oil_g_per_100g=5, baseline_oil_g_per_100g=3, dish_grams=100,
        oil_basis="unknown", name="milk",
    ) == 0.0


def test_oil_is_absolute_and_scales_with_effective_grams() -> None:
    one = compute_oil_delta(
        target_oil_g_per_100g=6, baseline_oil_g_per_100g=4, dish_grams=100,
        oil_basis="included", level="rich",
    )
    two = compute_oil_delta(
        target_oil_g_per_100g=6, baseline_oil_g_per_100g=4, dish_grams=200,
        oil_basis="included", level="rich",
    )
    assert two == pytest.approx(one * 2)


def test_oil_targets_by_category_and_level() -> None:
    assert oil_target_per_100g(name="dal", gravy="semi_gravy", level="standard") == 5
    assert oil_target_per_100g(name="dal", gravy="semi_gravy", level="rich") == 8
    assert oil_target_per_100g(name="cooked rice", gravy="none", level="standard") == 1.5
    assert oil_target_per_100g(name="cooked rice", gravy="dry", level="standard") == 4
    assert oil_target_per_100g(name="roti", gravy="dry", level="rich") == 6
    assert (
        oil_target_per_100g(
            name="dal", gravy="semi_gravy", level="standard", eating_context="restaurant"
        )
        == 9
    )


def test_energy_check() -> None:
    good, derived = energy_check(per100(120, 5, 15, 4))
    assert not good
    assert derived == pytest.approx(116)
    mismatch, _ = energy_check(per100(300, 2, 5, 1))
    assert mismatch


def test_energy_check_allows_a_few_kcal_of_fiber_rounding() -> None:
    # Spinach: USDA 23 kcal vs 4P+4C+9F ~29.5 kcal. The 6.5 kcal gap is
    # fiber/rounding, not a bad row; flagging it would put energy_mismatch on
    # every high-fiber vegetable.
    mismatch, _ = energy_check(per100(23, 2.86, 3.63, 0.39, fiber=2.2))
    assert not mismatch


def test_item_calories_include_one_oil_delta_only() -> None:
    computed = compute_item(
        item(
            "dal tadka",
            180,
            per100(116, 5.5, 14, 4.2, 3.5, 250),
            baseline_oil_g_per_100g=3,
        ),
        meal_oil_level="rich",
    )
    expected_delta = 5 * 180 / 100
    expected_kcal = 180 * 116 / 100 + expected_delta * 9
    assert computed["oil_delta_g"] == pytest.approx(expected_delta, abs=0.11)
    assert computed["kcal"] == pytest.approx(expected_kcal, abs=0.2)
    assert computed["fat_g"] == pytest.approx(180 * 4.2 / 100 + expected_delta, abs=0.1)
    assert "oil_adjusted" in computed["flags"]


def test_label_items_disable_oil_toggle() -> None:
    computed = compute_item(
        item(
            "packaged poha",
            80,
            per100(400, 8, 60, 12),
            source="label",
            oil_basis="none",
            baseline_oil_g_per_100g=0,
        )
    )
    assert computed["oil_delta_g"] == 0
    assert computed["kcal"] == pytest.approx(320, abs=0.2)


def test_unresolved_item_is_zero_and_flagged() -> None:
    computed = compute_item(
        item("mystery", 100, per100(0, 0, 0, 0), source="none")
    )
    assert computed["per_100g"] is None
    assert computed["kcal"] == 0
    assert "unresolved" in computed["flags"]
    assert computed["confidence"] <= 0.35


def test_ranges_contain_values() -> None:
    computed = compute_item(
        item("roti", 60, per100(297, 8, 50, 7, 4), baseline_oil_g_per_100g=2, gravy="dry")
    )
    low, high = computed["kcal_range"]
    assert low <= computed["kcal"] <= high
    assert computed["grams_range"][0] <= computed["grams"] <= computed["grams_range"][1]


REFERENCE_DISHES = [
    ("dal tadka", 180, per100(116, 5.5, 14, 4.2), 3.0, "semi_gravy", "standard"),
    ("cooked rice", 140, per100(130, 2.7, 28, 0.4), 1.0, "dry", "standard"),
    ("roti", 90, per100(297, 8, 50, 7), 2.0, "dry", "standard"),
    ("aloo sabzi", 150, per100(90, 2, 12, 4), 2.0, "dry", "standard"),
    ("paneer butter masala", 160, per100(180, 6, 8, 14), 5.0, "gravy", "standard"),
    ("biryani", 200, per100(170, 5, 22, 7), 4.0, "semi_gravy", "standard"),
    ("poha", 150, per100(130, 2.5, 22, 4), 2.0, "dry", "standard"),
    ("idli", 120, per100(58, 2, 12, 0.3), 0.5, "dry", "standard"),
    ("dosa", 100, per100(168, 4, 28, 4.5), 2.0, "dry", "standard"),
    ("chai", 150, per100(52, 1.5, 6, 2.4), 1.0, "plain", "standard"),
]


@pytest.mark.parametrize("name,grams,macros,baseline,gravy,level", REFERENCE_DISHES)
def test_reference_dish_energy_within_one_percent(
    name: str, grams: float, macros: dict[str, float], baseline: float, gravy: str, level: str
) -> None:
    computed = compute_item(
        item(name, grams, macros, baseline_oil_g_per_100g=baseline, gravy=gravy),
        meal_oil_level=level,
    )
    target = oil_target_per_100g(name=name, gravy=gravy, level=level)
    expected_delta = compute_oil_delta(
        target_oil_g_per_100g=target,
        baseline_oil_g_per_100g=baseline,
        dish_grams=grams,
        oil_basis="included",
        level=level,
        name=name,
        gravy=gravy,
    )
    expected = grams * macros["energy_kcal"] / 100 + expected_delta * 9
    assert computed["kcal"] == pytest.approx(expected, rel=0.01)
    assert computed["kcal"] == pytest.approx(
        grams * macros["energy_kcal"] / 100 + computed["oil_delta_g"] * 9, rel=0.01
    )


def test_compute_meal_totals_are_sums() -> None:
    meal = compute_meal(
        [
            item("dal tadka", 180, per100(116, 5.5, 14, 4.2), baseline_oil_g_per_100g=3),
            item(
                "cooked rice",
                140,
                per100(130, 2.7, 28, 0.4),
                baseline_oil_g_per_100g=1,
                gravy="dry",
            ),
        ]
    )
    assert meal["totals"]["kcal"] == pytest.approx(
        sum(entry["kcal"] for entry in meal["items"]), abs=0.2
    )
    assert meal["totals_range"]["kcal"][0] < meal["totals"]["kcal"]
    assert meal["totals_range"]["kcal"][1] > meal["totals"]["kcal"]


def test_display_rounds_to_nearest_five() -> None:
    assert display_kcal(522) == 520
    assert display_kcal(523) == 525


@pytest.mark.parametrize(
    "grams_range",
    [[0.0, 0.0], [100.0, 100.0], [300.0, 30.0], [None, None]],
)
def test_range_always_contains_the_point_estimate(grams_range) -> None:
    computed = compute_item(
        item(
            "cooked rice",
            150,
            per100(130, 2.7, 28, 0.4),
            baseline_oil_g_per_100g=0,
            gravy="none",
            grams_range=grams_range,
        )
    )
    low, high = computed["kcal_range"]
    assert low <= computed["kcal"] <= high
