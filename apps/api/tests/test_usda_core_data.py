"""Invariants for the curated USDA core used by grounding and public benchmarks."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import REPO_ROOT

CORE = REPO_ROOT / "data" / "public" / "usda_core.json"
STAPLES = REPO_ROOT / "data" / "public" / "indian_staples.json"
REQUIRED_MACROS = {"energy_kcal", "protein_g", "carb_g", "fat_g"}


def _foods(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["foods"]


def test_usda_core_rows_are_unique_and_complete() -> None:
    foods = _foods(CORE)
    ids = [food["id"] for food in foods]
    source_ids = [food["source_id"] for food in foods]
    assert len(ids) == len(set(ids))
    assert len(source_ids) == len(set(source_ids))
    assert len(foods) >= 90
    for food in foods:
        assert REQUIRED_MACROS.issubset(food["per_100g"]), food["name"]
        assert food["source"] == "usda"
        assert food["license"] == "CC0-1.0"
        assert food["oil_basis"] in {"none", "included", "unknown"}, food["name"]
        assert food["baseline_oil_g_per_100g"] >= 0.0


def test_benchmark_aliases_cover_generic_vlm_names() -> None:
    by_name = {food["name"]: food for food in _foods(CORE)}
    for name, alias in [
        ("Cod", "fish"),
        ("Blueberries", "berries"),
        ("Cheddar cheese", "cheese"),
        ("Italian dressing", "vinaigrette"),
        ("Wheat berries", "wheat berry"),
        ("Cheese pizza", "pizza"),
        ("Pork sausage", "breakfast sausage"),
        ("Hash browns", "hashbrowns"),
        ("Frozen yogurt", "froyo"),
        ("Tuna salad", "tuna mayo"),
    ]:
        assert alias in by_name[name]["aliases"], f"{name} missing alias {alias!r}"


def test_benchmark_composites_do_not_get_extra_oil() -> None:
    by_name = {food["name"]: food for food in _foods(CORE)}
    for name in (
        "Cheese pizza",
        "Pepperoni pizza",
        "Pork sausage",
        "Hash browns",
        "Brownies",
        "Italian dressing",
        "Mayonnaise",
    ):
        assert by_name[name]["oil_basis"] == "none", name
        assert by_name[name]["baseline_oil_g_per_100g"] == 0.0, name


def test_country_rice_alias_resolves_to_cooked_rice() -> None:
    rice = next(food for food in _foods(STAPLES) if food["name"] == "Cooked rice")
    assert "country rice" in rice["aliases"]
