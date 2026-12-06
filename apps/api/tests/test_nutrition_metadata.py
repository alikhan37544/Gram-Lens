"""Nutrition metadata and search-ranking invariants."""

from __future__ import annotations

from app.config import Settings
from app.db.nutrition import NutritionDB


def test_search_ranks_exact_food_first(settings: Settings) -> None:
    nutrition = NutritionDB(settings.nutrition_db_path)
    names = [candidate["name"] for candidate in nutrition.search_all("rice", limit=5)]
    assert names[0] == "Cooked rice"


def test_food_oil_basis_is_persisted(settings: Settings) -> None:
    nutrition = NutritionDB(settings.nutrition_db_path)
    curd = next(c for c in nutrition.search_all("curd", limit=3) if c["name"] == "Curd, plain")
    assert curd["oil_basis"] == "none"
    assert curd["baseline_oil_g_per_100g"] == 0.0
    dal = next(c for c in nutrition.search_all("dal", limit=3) if c["name"] == "Dal tadka")
    assert dal["oil_basis"] == "included"
    assert dal["baseline_oil_g_per_100g"] == 3.0
