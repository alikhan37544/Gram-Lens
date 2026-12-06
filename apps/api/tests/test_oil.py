"""Oil double-count and monotonicity tests."""

from __future__ import annotations

import pytest
from app.stages.stage3_math import (
    compute_item,
    compute_meal,
    compute_oil_delta,
    oil_target_per_100g,
)


def macros(kcal: float, protein: float, carb: float, fat: float) -> dict[str, float]:
    return {
        "energy_kcal": kcal,
        "protein_g": protein,
        "carb_g": carb,
        "fat_g": fat,
        "fiber_g": 0.0,
        "sugar_g": 0.0,
        "sodium_mg": 0.0,
        "sat_fat_g": 0.0,
        "trans_fat_g": 0.0,
    }


def base_item(**overrides):
    value = {
        "name": "dal tadka",
        "per_100g": macros(110, 5, 14, 3.5),
        "grams": 200,
        "grams_range": [170, 230],
        "eaten_fraction": 1.0,
        "source": "gramlens_curated",
        "grams_source": "kitchenware",
        "confidence": 0.85,
        "oil_basis": "included",
        "baseline_oil_g_per_100g": 4.0,
        "gravy": "semi_gravy",
    }
    value.update(overrides)
    return value


def test_oil_not_double_counted_across_two_items() -> None:
    one = compute_item(base_item())
    two = compute_item(base_item(name="aloo sabzi", gravy="dry"))
    meal = compute_meal(
        [base_item(), base_item(name="aloo sabzi", gravy="dry")]
    )
    assert meal["totals"]["kcal"] == pytest.approx(
        one["kcal"] + two["kcal"], abs=0.2
    )


def test_baseline_equal_to_target_adds_no_oil() -> None:
    computed = compute_item(base_item(baseline_oil_g_per_100g=5.0))
    assert computed["oil_delta_g"] == 0
    assert "oil_adjusted" not in computed["flags"]


def test_oil_delta_grows_monotonically_with_fill_fraction_portion() -> None:
    small = compute_item(base_item(grams=100), meal_oil_level="rich")
    large = compute_item(base_item(grams=200), meal_oil_level="rich")
    assert large["oil_delta_g"] > small["oil_delta_g"]
    assert large["kcal"] > small["kcal"]


def test_eaten_fraction_scales_food_and_oil() -> None:
    full = compute_item(base_item(eaten_fraction=1.0), meal_oil_level="rich")
    half = compute_item(base_item(eaten_fraction=0.5), meal_oil_level="rich")
    assert half["kcal"] == pytest.approx(full["kcal"] / 2, rel=0.01)
    assert half["oil_delta_g"] == pytest.approx(full["oil_delta_g"] / 2, abs=0.11)


def test_unknown_oil_basis_flags_estimate() -> None:
    computed = compute_item(base_item(oil_basis="unknown", baseline_oil_g_per_100g=0))
    assert "oil_estimate" in computed["flags"]
    assert any("Oil is estimated" in warning for warning in computed["warnings"])


def test_none_basis_adds_no_oil() -> None:
    delta = compute_oil_delta(
        target_oil_g_per_100g=5,
        baseline_oil_g_per_100g=4,
        dish_grams=200,
        oil_basis="none",
    )
    assert delta == 0.0


def test_restaurant_name_adds_oil_even_without_context() -> None:
    home = oil_target_per_100g(name="dal tadka", gravy="semi_gravy", level="standard")
    restaurant = oil_target_per_100g(
        name="restaurant dal tadka", gravy="semi_gravy", level="standard"
    )
    assert restaurant == pytest.approx(home + 4.0)


def test_one_dish_has_one_oil_record() -> None:
    computed = compute_item(
        base_item(grams=250, baseline_oil_g_per_100g=4), meal_oil_level="rich"
    )
    expected = compute_oil_delta(
        target_oil_g_per_100g=8,
        baseline_oil_g_per_100g=4,
        dish_grams=250,
        oil_basis="included",
        level="rich",
    )
    assert computed["oil_delta_g"] == pytest.approx(expected, abs=0.11)


@pytest.mark.parametrize("name", ["milk", "chai", "boiled egg", "curd", "boiled potato"])
def test_plain_foods_do_not_get_phantom_default_oil(name: str) -> None:
    computed = compute_item(
        base_item(
            name=name,
            gravy="none",
            oil_basis="none",
            baseline_oil_g_per_100g=0.0,
            per_100g=macros(62, 3.2, 4.8, 3.3),
        )
    )
    assert computed["oil_delta_g"] == 0.0
    assert computed["kcal"] == pytest.approx(62 * 2, rel=0.001)
