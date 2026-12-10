"""Invariants for the generated USDA broad grounding snapshot."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from app.config import REPO_ROOT

BROAD = REPO_ROOT / "data" / "public" / "usda_broad.json.gz"
CORE = REPO_ROOT / "data" / "public" / "usda_core.json"
REQUIRED_MACROS = {"energy_kcal", "protein_g", "carb_g", "fat_g"}


def _payload(path: Path) -> dict:
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


def test_broad_snapshot_is_large_public_and_complete() -> None:
    payload = _payload(BROAD)
    foods = payload["foods"]
    core_ids = {food["id"] for food in _payload(CORE)["foods"]}
    ids = {food["id"] for food in foods}

    assert len(foods) >= 10_000
    assert len(ids) == len(foods)
    assert not (ids & core_ids), "curated core rows must not be duplicated in the broad file"
    assert payload["dataset"]["license"] == "CC0-1.0"
    assert payload["dataset"]["source"] == "usda"
    for food in foods:
        assert REQUIRED_MACROS.issubset(food["per_100g"]), food["name"]
        assert food["source"] == "usda"
        assert food["license"] == "CC0-1.0"
        assert isinstance(food.get("aliases"), list) and food["aliases"], food["name"]
        assert food["oil_basis"] in {"none", "included", "unknown"}, food["name"]


def test_broad_snapshot_covers_common_names_and_indian_dishes() -> None:
    broad = _payload(BROAD)["foods"]
    core = _payload(CORE)["foods"]
    by_name = {food["name"]: food for food in [*broad, *core]}

    assert "Whole-wheat bread" in by_name  # curated core row (kept out of broad)
    assert "Bread, naan" in by_name
    assert "Bread, paratha" in by_name
    assert "Samosa" in by_name
    assert "Idli" in by_name
    assert "Dosa, plain" in by_name
    assert "Chicken curry" in by_name
    assert "Dal" in by_name

    bread = by_name["Whole-wheat bread"]
    assert "bread" in {alias.casefold() for alias in bread["aliases"]}
    assert "whole wheat bread" in {alias.casefold() for alias in bread["aliases"]}

    naan = by_name["Bread, naan"]
    assert any("naan" in alias.casefold() for alias in naan["aliases"])


def test_oil_basis_reflects_the_published_food() -> None:
    foods = _payload(BROAD)["foods"]
    by_name = {food["name"]: food for food in foods}

    # Plain cooked rice has no added fat; Stage 3 must not invent an oil delta.
    rice = by_name["Rice, white, long-grain, regular, enriched, cooked"]
    assert rice["oil_basis"] == "none"
    # FNDDS mixed dishes are as-eaten and include their cooking fat.
    assert by_name["Samosa"]["oil_basis"] == "included"
    assert by_name["Bread, naan"]["oil_basis"] == "included"


def test_alias_generation_does_not_turn_qualifiers_into_food_names() -> None:
    import sys

    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from import_usda import name_aliases

    relish = {alias.casefold() for alias in name_aliases("Pickle relish, hamburger")}
    assert "hamburger" not in relish
    assert "pickle relish" in relish

    # "chappatti or roti" genuinely carries alternative dish names.
    roti = {alias.casefold() for alias in name_aliases("Bread, chappatti or roti")}
    assert "roti" in roti
