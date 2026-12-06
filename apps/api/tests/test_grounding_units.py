"""Grounding unit-resolution regressions."""

from __future__ import annotations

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
