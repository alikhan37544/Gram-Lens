"""Offline checks for the Nutrition5k benchmark metric code."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from eval_n5k import compute_row, summarize  # noqa: E402


def _truth() -> dict:
    return {
        "dish": "dish_test",
        "gt_kcal": 200.0,
        "gt_mass": 100.0,
        "gt_fat": 10.0,
        "gt_carb": 20.0,
        "gt_protein": 5.0,
        "n_ingredients": 3,
        "ingredients": [{"name": "test"}],
        "clean": True,
        "exclude_reason": None,
    }


def _meal() -> dict:
    return {
        "title": "test",
        "status": "review",
        "provider": "mock",
        "model": "mock",
        "totals": {"kcal": 220.0, "fat_g": 11.0, "carb_g": 22.0, "protein_g": 6.0},
        "totals_range": {"kcal": [180.0, 240.0]},
        "items": [
            {"name": "a", "grams": 60, "kcal": 120, "source": "usda", "confidence": 0.8},
            {"name": "b", "grams": 50, "kcal": 100, "source": "none", "confidence": 0.3},
        ],
        "warnings": [],
        "ambiguities": [],
        "cost_usd": 0.001,
        "latency_ms": 800,
    }


def test_compute_row_and_summary() -> None:
    row = compute_row(_truth(), _meal(), {"attempt": 2}, wall_ms=1500)
    assert row["ape"] == 10.0
    assert row["mass_ape"] == 10.0
    assert row["range_covered"] is True
    assert row["unresolved"] == 1

    summary = summarize([row])
    assert summary["n_clean"] == 1
    assert summary["calorie_mape"] == 10.0
    assert summary["calorie_mae"] == 20.0
    assert summary["range_coverage"] == 1.0
    assert summary["unresolved_rate"] == 0.5
    assert summary["attempts_gt1"] == 1
