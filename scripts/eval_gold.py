#!/usr/bin/env python3
"""Evaluate GramLens predictions against a weighed gold-set manifest.

Inputs
------
Predictions CSV (one row per meal)::

    meal_id,predicted_kcal,actual_kcal
    meal-01,520,508

``actual_kcal`` is optional when ``--gold`` and ``--nutrition-db`` are provided;
the evaluator then computes the truth from the gold components. Optional
``predicted_<macro>_g`` / ``actual_<macro>_g`` columns add macro MAE.

Gold CSV (one row per component), matching ``evals/gold/manifest.schema.json``::

    meal_id,date,dish,component,grams,weighed,source,oil_g,notes

When computing from the nutrition DB, ``oil_g`` is treated as the *total* oil
for that component. If the matched record has ``oil_basis=included``, its
baseline oil is subtracted first so oil is never double-counted.

Metrics
-------
* calorie MAPE (primary), with a percentile bootstrap 95% CI
* MAE, median absolute error, MdAPE, RMSE, bias (kcal and %)
* share of meals within +/-10%, +/-20%, +/-25%
* macro MAE for protein/carb/fat/fiber when pairs are available
* subsets: all meals, fully weighed meals, unweighed meals

Gate
----
``--gate`` enforces docs/EVAL.md: MAPE <= 20% (scale+label), 25% (kitchenware
presets) or 35% (VLM only), plus the regression rule ``current MAPE <=
baseline MAPE + 3.0`` when ``--baseline-json`` is supplied. The gate uses the
weighed subset when one exists (``--gate-subset auto``).

Examples
--------
    uv run python scripts/eval_gold.py --self-test
    uv run python scripts/eval_gold.py \
        --predictions evals/predictions/synthetic_predictions.csv \
        --gold evals/predictions/synthetic_gold.csv
    uv run python scripts/eval_gold.py \
        --predictions run.csv --gold evals/gold/manifest.csv \
        --nutrition-db data/nutrition.db --gate --evidence preset \
        --baseline-json evals/baseline.json --json-out evals/last_run.json

This tool never reads private data by default; it only reads the paths you pass.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import sqlite3
import statistics
import sys
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

EVIDENCE_LIMITS = {"scale": 20.0, "preset": 25.0, "vlm": 35.0}
REGRESSION_LIMIT = 3.0
MACROS = ("protein", "carb", "fat", "fiber")


class EvalError(Exception):
    """Input or data error; reported without a traceback."""


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_text(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[\W_]+", " ", text, flags=re.UNICODE).strip()


def normalize_header(value: str) -> str:
    return re.sub(r"[\W_]+", "_", value.strip().casefold()).strip("_")


def parse_number(value: Any, field: str, line: int, *, required: bool = True) -> float | None:
    text = "" if value is None else str(value).strip()
    if not text:
        if required:
            raise EvalError(f"line {line}: {field} is required")
        return None
    # Quoted CSVs often carry decimal commas ("1,5"). Keep them as decimals;
    # only strip commas when they are thousands separators.
    if re.fullmatch(r"[+-]?\d+,\d{1,2}", text):
        text = text.replace(",", ".")
    elif re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+", text):
        text = text.replace(",", "")
    else:
        text = text.replace(",", "")
    match = re.match(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)", text)
    if not match:
        raise EvalError(f"line {line}: {field}={value!r} is not a number")
    return float(match.group(0))


def parse_bool(value: Any, field: str, line: int) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().casefold()
    if not text:
        return None
    if text in {"true", "1", "yes", "y", "weighed"}:
        return True
    if text in {"false", "0", "no", "n", "unweighed"}:
        return False
    raise EvalError(f"line {line}: {field}={value!r} is not a boolean")


def read_csv(path: Path) -> tuple[list[str], list[tuple[int, dict[str, str]]]]:
    if not path.is_file():
        raise EvalError(f"CSV not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise EvalError(f"{path}: missing header row")
        headers = [normalize_header(name) for name in reader.fieldnames if name is not None]
        if len(headers) != len(set(headers)):
            raise EvalError(f"{path}: duplicate column names after normalization: {headers}")
        rows: list[tuple[int, dict[str, str]]] = []
        for line, raw in enumerate(reader, start=2):
            if raw is None:
                continue
            row: dict[str, str] = {}
            for key, value in raw.items():
                if key is None:
                    continue
                row[normalize_header(key)] = (value or "").strip()
            if not any(row.values()):
                continue
            rows.append((line, row))
    if not rows:
        raise EvalError(f"{path}: no data rows")
    return headers, rows


def pick(row: dict[str, str], names: tuple[str, ...]) -> str | None:
    for name in names:
        if name in row:
            return row[name]
    return None


def load_predictions(path: Path) -> tuple[dict[str, dict[str, Any]], list[str]]:
    headers, rows = read_csv(path)
    warnings: list[str] = []
    predictions: dict[str, dict[str, Any]] = {}
    for line, row in rows:
        meal_id = pick(row, ("meal_id", "id", "meal"))
        if not meal_id:
            raise EvalError(f"{path} line {line}: meal_id is required")
        if meal_id in predictions:
            raise EvalError(f"{path} line {line}: duplicate meal_id {meal_id!r}")
        predicted = parse_number(
            pick(
                row, ("predicted_kcal", "pred_kcal", "predicted_calories", "predicted_energy_kcal")
            ),
            "predicted_kcal",
            line,
        )
        assert predicted is not None
        if predicted < 0:
            raise EvalError(f"{path} line {line}: predicted_kcal must be >= 0")
        actual = parse_number(
            pick(row, ("actual_kcal", "gold_kcal", "actual_calories", "true_kcal")),
            "actual_kcal",
            line,
            required=False,
        )
        if actual is not None and actual <= 0:
            raise EvalError(f"{path} line {line}: actual_kcal must be > 0")
        weighed = parse_bool(pick(row, ("weighed",)), "weighed", line)
        macros: dict[str, float | None] = {}
        for macro in MACROS:
            macros[macro] = parse_number(
                pick(row, (f"predicted_{macro}_g", f"pred_{macro}_g")),
                f"predicted_{macro}_g",
                line,
                required=False,
            )
        actual_macros: dict[str, float | None] = {}
        for macro in MACROS:
            actual_macros[macro] = parse_number(
                pick(row, (f"actual_{macro}_g", f"gold_{macro}_g")),
                f"actual_{macro}_g",
                line,
                required=False,
            )
        predictions[meal_id] = {
            "meal_id": meal_id,
            "predicted_kcal": predicted,
            "actual_kcal": actual,
            "weighed": weighed,
            "predicted_macros": macros,
            "actual_macros": actual_macros,
            "date": pick(row, ("date", "local_date")) or "",
            "line": line,
        }
    if not predictions:
        raise EvalError(f"{path}: no predictions")
    if "actual_kcal" not in headers and "gold_kcal" not in headers:
        warnings.append("predictions CSV has no actual_kcal; --gold + --nutrition-db are required")
    return predictions, warnings


def load_gold(path: Path) -> tuple[dict[str, dict[str, Any]], list[str]]:
    headers, rows = read_csv(path)
    warnings: list[str] = []
    has_weighed = "weighed" in headers
    meals: dict[str, dict[str, Any]] = {}
    for line, row in rows:
        meal_id = pick(row, ("meal_id", "id", "meal"))
        component = pick(row, ("component", "item", "food"))
        if not meal_id:
            raise EvalError(f"{path} line {line}: meal_id is required")
        if not component:
            raise EvalError(f"{path} line {line}: component is required")
        grams = parse_number(pick(row, ("grams", "weight_g", "weight")), "grams", line)
        assert grams is not None
        if grams < 0:
            raise EvalError(f"{path} line {line}: grams must be >= 0")
        oil_g = parse_number(pick(row, ("oil_g", "oil", "ghee_g")), "oil_g", line, required=False)
        if oil_g is not None and oil_g < 0:
            raise EvalError(f"{path} line {line}: oil_g must be >= 0")
        weighed = parse_bool(pick(row, ("weighed",)), "weighed", line)
        if has_weighed and weighed is None:
            warnings.append(f"{path} line {line}: empty weighed treated as false")
            weighed = False
        component_record = {
            "meal_id": meal_id,
            "component": component,
            "grams": grams,
            "oil_g": oil_g or 0.0,
            "weighed": weighed,
            "food_id": pick(row, ("food_id", "source_id")) or "",
            "source": pick(row, ("source",)) or "",
            "notes": pick(row, ("notes", "note")) or "",
            "line": line,
        }
        meal = meals.get(meal_id)
        if meal is None:
            meal = {
                "meal_id": meal_id,
                "date": pick(row, ("date",)) or "",
                "dish": pick(row, ("dish",)) or "",
                "components": [],
                "weighed_values": [],
            }
            meals[meal_id] = meal
        meal["components"].append(component_record)
        if weighed is not None:
            meal["weighed_values"].append(weighed)
    if not meals:
        raise EvalError(f"{path}: no gold meals")
    for meal in meals.values():
        values = meal.pop("weighed_values")
        if not values:
            meal["weighed"] = None
        else:
            meal["weighed"] = all(values)
    return meals, warnings


class NutritionMatcher:
    """Read-only matcher over nutrition.db (foods + recipe oil fields)."""

    BASE_SELECT = """
    SELECT f.id, f.name, f.source, f.category, f.energy_kcal_100g,
           f.protein_g_100g, f.carb_g_100g, f.fat_g_100g, f.fiber_g_100g,
           COALESCE(
             r.baseline_oil_g_per_100g, f.baseline_oil_g_per_100g, 0.0
           ) AS baseline_oil_g_per_100g,
           COALESCE(r.oil_basis, f.oil_basis, 'none') AS oil_basis
    FROM foods f
    LEFT JOIN recipes r ON r.id = f.id
    """
    SOURCE_PRIORITY = {"gramlens_curated": 0, "usda": 1, "user": 2, "label": 3, "off": 4}

    def __init__(self, path: Path) -> None:
        self.path = path
        if not path.is_file():
            raise EvalError(f"nutrition DB not found: {path}")
        try:
            self.conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        except sqlite3.Error as exc:
            raise EvalError(f"cannot open nutrition DB {path}: {exc}") from exc
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA query_only=ON")
        try:
            self.conn.execute("SELECT 1 FROM foods LIMIT 1")
        except sqlite3.Error as exc:
            self.conn.close()
            raise EvalError(f"{path} is not a GramLens nutrition DB: {exc}") from exc

    def close(self) -> None:
        self.conn.close()

    def _query(self, where: str, params: tuple[Any, ...], limit: int = 20) -> list[dict[str, Any]]:
        sql = f"{self.BASE_SELECT} WHERE {where} LIMIT ?"
        return [dict(row) for row in self.conn.execute(sql, (*params, limit))]

    def _sort_exact(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return sorted(
            rows,
            key=lambda row: (self.SOURCE_PRIORITY.get(row["source"], 9), row["id"]),
        )

    def match(
        self, name: str, food_id: str | None = None, show_matches: bool = False
    ) -> tuple[dict[str, Any], str, list[dict[str, Any]], str | None]:
        raw = (name or "").strip()
        if not raw:
            raise EvalError("cannot match an empty component name")
        if food_id:
            rows = self._query("f.id = ?", (food_id,))
            if not rows:
                raise EvalError(f"gold food_id {food_id!r} not found in nutrition DB")
            return rows[0], "food_id", [], None

        exact = self._query("lower(trim(f.name)) = ?", (raw.casefold(),))
        if exact:
            ordered = self._sort_exact(exact)
            warning = None
            if len(ordered) > 1:
                warning = (
                    f"ambiguous name {raw!r}; using {ordered[0]['name']!r}; "
                    f"alternatives: {', '.join(row['name'] for row in ordered[1:4])}"
                )
            return ordered[0], "name", ordered[1:4], warning

        alias = [
            dict(row)
            for row in self.conn.execute(
                """
                SELECT f.id, f.name, f.source, f.category, f.energy_kcal_100g,
                       f.protein_g_100g, f.carb_g_100g, f.fat_g_100g, f.fiber_g_100g,
                       COALESCE(r.baseline_oil_g_per_100g, 0.0) AS baseline_oil_g_per_100g,
                       COALESCE(r.oil_basis, 'none') AS oil_basis
                FROM foods f
                JOIN food_aliases a ON a.food_id = f.id
                LEFT JOIN recipes r ON r.id = f.id
                WHERE lower(trim(a.alias)) = ?
                LIMIT 20
                """,
                (raw.casefold(),),
            )
        ]
        if alias:
            ordered = self._sort_exact(alias)
            warning = None
            if len(ordered) > 1:
                warning = (
                    f"ambiguous alias {raw!r}; using {ordered[0]['name']!r}; "
                    f"alternatives: {', '.join(row['name'] for row in ordered[1:4])}"
                )
            return ordered[0], "alias", ordered[1:4], warning

        tokens = [
            token for token in re.findall(r"[a-z0-9]+", normalize_text(raw)) if len(token) >= 2
        ]
        if not tokens:
            raise EvalError(f"cannot build a search query from {raw!r}")
        fts_query = " OR ".join(f'"{token}"' for token in tokens)
        try:
            rows = [
                dict(row)
                for row in self.conn.execute(
                    f"""
                    {self.BASE_SELECT}
                    JOIN foods_fts ON foods_fts.rowid = f.rowid
                    WHERE foods_fts MATCH ?
                    ORDER BY bm25(foods_fts, 10.0, 1.0, 5.0), f.name
                    LIMIT 5
                    """,
                    (fts_query,),
                )
            ]
        except sqlite3.Error as exc:
            raise EvalError(f"FTS search failed for {raw!r}: {exc}") from exc
        if not rows:
            raise EvalError(
                f"no nutrition DB match for component {raw!r}; add an alias, use a food_id "
                "column in the gold CSV, or supply actual_kcal in the predictions CSV"
            )
        warning = f"fuzzy FTS match {raw!r} -> {rows[0]['name']!r}"
        if show_matches:
            warning += f"; candidates: {', '.join(row['name'] for row in rows[:4])}"
        else:
            warning += "; pass --show-matches to inspect candidates"
        return rows[0], "fts", rows[1:4], warning


def compute_gold_actual(
    meal: dict[str, Any],
    matcher: NutritionMatcher,
    show_matches: bool,
    warnings: list[str],
) -> dict[str, Any]:
    total_kcal = 0.0
    macros = {macro: 0.0 for macro in MACROS}
    details: list[dict[str, Any]] = []
    for component in meal["components"]:
        grams = float(component["grams"])
        if grams == 0:
            continue
        chosen, method, alternatives, warning = matcher.match(
            component["component"], component.get("food_id") or None, show_matches
        )
        if warning:
            warnings.append(warning)
        energy = chosen.get("energy_kcal_100g")
        if energy is None:
            raise EvalError(
                f"matched {chosen['id']!r} for {component['component']!r} has no energy value"
            )
        base_kcal = grams * float(energy) / 100.0
        oil_g = float(component.get("oil_g") or 0.0)
        baseline_total = float(chosen.get("baseline_oil_g_per_100g") or 0.0) * grams / 100.0
        oil_basis = chosen.get("oil_basis") or "none"
        if oil_basis == "included":
            oil_delta = max(0.0, oil_g - baseline_total)
        else:
            oil_delta = oil_g
            if oil_basis == "unknown" and oil_g > 0:
                warnings.append(
                    f"{component['component']!r} matched an oil_basis=unknown record; "
                    "full oil_g added"
                )
        component_kcal = base_kcal + oil_delta * 9.0
        component_macros = {
            "protein": grams * float(chosen.get("protein_g_100g") or 0.0) / 100.0,
            "carb": grams * float(chosen.get("carb_g_100g") or 0.0) / 100.0,
            "fat": grams * float(chosen.get("fat_g_100g") or 0.0) / 100.0 + oil_delta,
            "fiber": grams * float(chosen.get("fiber_g_100g") or 0.0) / 100.0,
        }
        total_kcal += component_kcal
        for macro in MACROS:
            macros[macro] += component_macros[macro]
        details.append(
            {
                "component": component["component"],
                "grams": grams,
                "matched_id": chosen["id"],
                "matched_name": chosen["name"],
                "match_method": method,
                "alternatives": [row["name"] for row in alternatives],
                "oil_g": oil_g,
                "baseline_oil_g": round(baseline_total, 3),
                "oil_delta_g": round(oil_delta, 3),
                "base_kcal": round(base_kcal, 3),
                "kcal": round(component_kcal, 3),
                "macros_g": {key: round(value, 3) for key, value in component_macros.items()},
            }
        )
    return {
        "actual_kcal": total_kcal,
        "actual_macros": macros,
        "matched_components": details,
        "matched_count": len(details),
    }


def build_meals(
    predictions: dict[str, dict[str, Any]],
    gold: dict[str, dict[str, Any]] | None,
    matcher: NutritionMatcher | None,
    allow_missing: bool,
    show_matches: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    meals: list[dict[str, Any]] = []

    if gold is not None:
        extra = sorted(set(gold) - set(predictions))
        if extra:
            message = f"gold meals without predictions: {', '.join(extra[:8])}"
            if allow_missing:
                warnings.append(message + " (allowed)")
            else:
                raise EvalError(message + " (use --allow-missing to evaluate the subset)")

    for meal_id, prediction in predictions.items():
        actual = prediction["actual_kcal"]
        actual_source = "predictions_csv" if actual is not None else None
        actual_macros = dict(prediction["actual_macros"])
        weighed = prediction.get("weighed")
        gold_meal = None
        if gold is not None:
            gold_meal = gold.get(meal_id)
            if gold_meal is None:
                message = f"prediction meal {meal_id!r} is missing from the gold CSV"
                if allow_missing:
                    warnings.append(message + " (allowed)")
                    continue
                raise EvalError(message + " (use --allow-missing to evaluate the subset)")
            weighed = gold_meal["weighed"]
            computed = None
            if matcher is not None:
                try:
                    computed = compute_gold_actual(gold_meal, matcher, show_matches, warnings)
                except EvalError as exc:
                    if actual is None:
                        raise
                    warnings.append(
                        f"{meal_id}: could not recompute DB truth ({exc}); "
                        "using actual_kcal from the predictions CSV"
                    )
            if computed is not None:
                if actual is not None and actual > 0:
                    delta_pct = abs(computed["actual_kcal"] - actual) / actual * 100.0
                    if delta_pct > 5.0:
                        warnings.append(
                            f"{meal_id}: prediction actual_kcal {actual:.1f} disagrees with "
                            f"gold+DB {computed['actual_kcal']:.1f} ({delta_pct:.1f}%); "
                            "using the independent gold+DB truth"
                        )
                # The gold components + truth table are the scored truth, not
                # a convenient actual_kcal column in the predictions file.
                actual = computed["actual_kcal"]
                actual_source = "gold+nutrition_db"
                for macro in MACROS:
                    if actual_macros.get(macro) is None:
                        actual_macros[macro] = computed["actual_macros"].get(macro)
            elif actual is None:
                raise EvalError(
                    f"{meal_id}: no actual_kcal in predictions; pass --nutrition-db to compute "
                    "truth from the gold components"
                )
        elif actual is None:
            raise EvalError(f"{meal_id}: actual_kcal is required when --gold is not provided")

        if actual is None or actual <= 0:
            raise EvalError(f"{meal_id}: actual calories must be > 0 for percentage errors")
        predicted = float(prediction["predicted_kcal"])
        error = predicted - actual
        meals.append(
            {
                "meal_id": meal_id,
                "date": (gold_meal or {}).get("date") or prediction.get("date") or "",
                "predicted_kcal": predicted,
                "actual_kcal": float(actual),
                "actual_source": actual_source,
                "weighed": weighed,
                "error_kcal": error,
                "abs_error_kcal": abs(error),
                "ape_pct": abs(error) / actual * 100.0,
                "signed_pct": error / actual * 100.0,
                "predicted_macros": prediction["predicted_macros"],
                "actual_macros": actual_macros,
            }
        )
    if not meals:
        raise EvalError("no meals left to evaluate")
    return meals, warnings


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        raise ValueError("percentile of empty list")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[low]
    fraction = rank - low
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * fraction


def bootstrap_ci(values: list[float], samples: int, seed: int) -> tuple[float, float]:
    if not values:
        return (math.nan, math.nan)
    if samples <= 0:
        raise ValueError("bootstrap samples must be > 0")
    rng = random.Random(seed)
    count = len(values)
    means: list[float] = []
    for _ in range(samples):
        total = 0.0
        for _ in range(count):
            total += values[rng.randrange(count)]
        means.append(total / count)
    means.sort()
    return percentile(means, 2.5), percentile(means, 97.5)


def compute_metrics(meals: list[dict[str, Any]], samples: int, seed: int) -> dict[str, Any]:
    valid = [meal for meal in meals if meal["actual_kcal"] > 0]
    if not valid:
        return {
            "n": 0,
            "mape": None,
            "mape_ci_low": None,
            "mape_ci_high": None,
            "mae_kcal": None,
            "median_abs_error_kcal": None,
            "mdape": None,
            "bias_kcal": None,
            "bias_pct": None,
            "within_10_pct": None,
            "within_20_pct": None,
            "within_25_pct": None,
            "rmse_kcal": None,
        }
    apes = [meal["ape_pct"] for meal in valid]
    errors = [meal["error_kcal"] for meal in valid]
    abs_errors = [meal["abs_error_kcal"] for meal in valid]
    signed_pcts = [meal["signed_pct"] for meal in valid]
    n = len(valid)
    low, high = bootstrap_ci(apes, samples, seed)
    return {
        "n": n,
        "mape": sum(apes) / n,
        "mape_ci_low": low,
        "mape_ci_high": high,
        "mae_kcal": sum(abs_errors) / n,
        "median_abs_error_kcal": statistics.median(abs_errors),
        "mdape": statistics.median(apes),
        "bias_kcal": sum(errors) / n,
        "bias_pct": sum(signed_pcts) / n,
        "within_10_pct": sum(1 for ape in apes if ape <= 10.0) / n * 100.0,
        "within_20_pct": sum(1 for ape in apes if ape <= 20.0) / n * 100.0,
        "within_25_pct": sum(1 for ape in apes if ape <= 25.0) / n * 100.0,
        "rmse_kcal": math.sqrt(sum(error * error for error in errors) / n),
    }


def compute_macro_mae(meals: list[dict[str, Any]]) -> dict[str, dict[str, float | int]]:
    result: dict[str, dict[str, float | int]] = {}
    for macro in MACROS:
        pairs: list[tuple[float, float]] = []
        for meal in meals:
            predicted = meal["predicted_macros"].get(macro)
            actual = meal["actual_macros"].get(macro)
            if predicted is not None and actual is not None:
                pairs.append((float(predicted), float(actual)))
        if pairs:
            result[macro] = {
                "n": len(pairs),
                "mae_g": sum(abs(pred - actual) for pred, actual in pairs) / len(pairs),
            }
    return result


def subset(meals: list[dict[str, Any]], weighed: bool | None) -> list[dict[str, Any]]:
    if weighed is None:
        return list(meals)
    return [meal for meal in meals if meal["weighed"] is weighed]


def evaluate_gate(
    metrics: dict[str, Any],
    max_mape: float,
    baseline_mape: float | None,
) -> list[dict[str, Any]]:
    mape = metrics["mape"]
    if mape is None:
        return [{"name": "mape_present", "passed": False, "detail": "no evaluable meals"}]
    checks: list[dict[str, Any]] = [
        {
            "name": "max_mape",
            "passed": mape <= max_mape,
            "value": mape,
            "limit": max_mape,
            "detail": f"{mape:.2f}% <= {max_mape:.1f}%",
        }
    ]
    if baseline_mape is not None:
        delta = mape - baseline_mape
        checks.append(
            {
                "name": "regression",
                "passed": delta <= REGRESSION_LIMIT + 1e-9,
                "value": delta,
                "limit": REGRESSION_LIMIT,
                "baseline_mape": baseline_mape,
                "detail": (
                    f"baseline {baseline_mape:.2f}% -> {mape:.2f}% "
                    f"({delta:+.2f} pts; limit +{REGRESSION_LIMIT:.1f})"
                ),
            }
        )
    return checks


def load_baseline_mape(path: Path, preferred: str = "overall") -> float:
    if not path.is_file():
        raise EvalError(f"baseline JSON not found: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvalError(f"{path}: invalid JSON: {exc}") from exc
    candidates: list[Any] = []
    if isinstance(payload, dict):
        if preferred in {"overall", "weighed"} and isinstance(payload.get(preferred), dict):
            candidates.append(payload[preferred].get("mape"))
        candidates.extend(
            [
                payload.get("mape"),
                payload.get("calorie_mape"),
                (payload.get("overall") or {}).get("mape")
                if isinstance(payload.get("overall"), dict)
                else None,
                (payload.get("weighed") or {}).get("mape")
                if isinstance(payload.get("weighed"), dict)
                else None,
                (payload.get("metrics") or {}).get("mape")
                if isinstance(payload.get("metrics"), dict)
                else None,
            ]
        )
    for candidate in candidates:
        if isinstance(candidate, (int, float)) and math.isfinite(float(candidate)):
            if float(candidate) < 0:
                break
            return float(candidate)
    raise EvalError(
        f"{path}: could not find a MAPE value (expected one of mape, overall.mape, weighed.mape)"
    )


def fmt(value: float | None, digits: int = 2, suffix: str = "") -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    return f"{value:.{digits}f}{suffix}"


def print_metrics(label: str, metrics: dict[str, Any], samples: int, seed: int) -> None:
    if metrics["n"] == 0:
        print(f"{label}: n=0 (skipped)")
        return
    print(f"{label} (n={metrics['n']})")
    print(
        f"  MAPE {fmt(metrics['mape'], 2, '%')}  "
        f"95% CI [{fmt(metrics['mape_ci_low'], 2, '%')}, {fmt(metrics['mape_ci_high'], 2, '%')}]  "
        f"(bootstrap {samples}, seed {seed})"
    )
    print(
        f"  MAE {fmt(metrics['mae_kcal'], 1, ' kcal')}  "
        f"median |error| {fmt(metrics['median_abs_error_kcal'], 1, ' kcal')}  "
        f"MdAPE {fmt(metrics['mdape'], 2, '%')}"
    )
    print(
        f"  bias {fmt(metrics['bias_kcal'], 1, ' kcal')} "
        f"({fmt(metrics['bias_pct'], 2, '%')})  "
        f"RMSE {fmt(metrics['rmse_kcal'], 1, ' kcal')}"
    )
    print(
        f"  within +/-10% {fmt(metrics['within_10_pct'], 1, '%')}  "
        f"+/-20% {fmt(metrics['within_20_pct'], 1, '%')}  "
        f"+/-25% {fmt(metrics['within_25_pct'], 1, '%')}"
    )


def print_meal_table(meals: list[dict[str, Any]]) -> None:
    print("Per-meal results:")
    print(
        f"  {'meal_id':24s} {'actual':>8s} {'pred':>8s} {'error':>8s} "
        f"{'APE':>7s} {'weighed':>8s}  source"
    )
    for meal in meals:
        weighed = "yes" if meal["weighed"] is True else ("no" if meal["weighed"] is False else "?")
        print(
            f"  {meal['meal_id'][:24]:24s} {meal['actual_kcal']:8.1f} "
            f"{meal['predicted_kcal']:8.1f} {meal['error_kcal']:+8.1f} "
            f"{meal['ape_pct']:6.1f}% {weighed:>8s}  {meal['actual_source']}"
        )


def print_macro_mae(macros: dict[str, dict[str, float | int]]) -> None:
    if not macros:
        print("Macro MAE: no paired predicted/actual macro columns")
        return
    print("Macro MAE:")
    for macro in MACROS:
        if macro in macros:
            item = macros[macro]
            print(f"  {macro:7s} {fmt(float(item['mae_g']), 2, ' g')} (n={item['n']})")


def resolve_gate_meals(meals: list[dict[str, Any]], mode: str) -> tuple[list[dict[str, Any]], str]:
    weighed = [meal for meal in meals if meal["weighed"] is True]
    if not weighed:
        raise EvalError(
            "gate requires weighed=true meals; run without --gate to inspect "
            "unweighed results"
        )
    if mode == "all" and len(weighed) != len(meals):
        raise EvalError(
            "gate cannot mix unweighed meals; mark them weighed=false and use "
            "--gate-subset weighed"
        )
    return weighed, "weighed"


def run_self_test() -> int:
    checks = 0

    def check(condition: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(message)
        print(f"  ok {checks:02d}: {message}")

    print("eval_gold self-test (synthetic data only)")

    def meal(
        meal_id: str,
        actual: float,
        predicted: float,
        weighed: bool = True,
        macros: tuple[float, float] | None = None,
    ) -> dict[str, Any]:
        error = predicted - actual
        return {
            "meal_id": meal_id,
            "actual_kcal": actual,
            "predicted_kcal": predicted,
            "weighed": weighed,
            "error_kcal": error,
            "abs_error_kcal": abs(error),
            "ape_pct": abs(error) / actual * 100.0,
            "signed_pct": error / actual * 100.0,
            "predicted_macros": {"protein": macros[0] if macros else None},
            "actual_macros": {"protein": macros[1] if macros else None},
        }

    meals = [
        meal("s1", 100.0, 110.0, True, (12.0, 10.0)),
        meal("s2", 200.0, 180.0, True),
        meal("s3", 300.0, 360.0, False),
        meal("s4", 400.0, 400.0, False),
    ]
    metrics = compute_metrics(meals, samples=2000, seed=7)
    check(abs(metrics["mape"] - 10.0) < 1e-9, "MAPE of known APEs is 10.0%")
    check(abs(metrics["mae_kcal"] - 22.5) < 1e-9, "MAE of known errors is 22.5 kcal")
    check(abs(metrics["bias_kcal"] - 12.5) < 1e-9, "bias of known errors is +12.5 kcal")
    check(abs(metrics["within_10_pct"] - 75.0) < 1e-9, "within +/-10% is 75%")
    check(abs(metrics["within_20_pct"] - 100.0) < 1e-9, "within +/-20% is 100%")
    check(abs(metrics["mdape"] - 10.0) < 1e-9, "MdAPE of known APEs is 10.0%")
    check(
        metrics["mape_ci_low"] <= metrics["mape"] <= metrics["mape_ci_high"],
        "bootstrap CI contains the point estimate",
    )
    check(metrics["mape_ci_low"] <= metrics["mape_ci_high"], "bootstrap CI is ordered")
    repeat = compute_metrics(meals, samples=2000, seed=7)
    check(repeat == metrics, "bootstrap is deterministic for a fixed seed")

    macro = compute_macro_mae(meals)
    check(macro["protein"]["mae_g"] == 2.0, "macro MAE for protein is 2.0 g")

    weighed_metrics = compute_metrics(subset(meals, True), samples=1000, seed=7)
    check(weighed_metrics["n"] == 2, "weighed subset has 2 meals")

    gate_ok = evaluate_gate(metrics, max_mape=35.0, baseline_mape=8.0)
    check(all(item["passed"] for item in gate_ok), "gate passes at max 35% and +2 pts regression")
    gate_fail = evaluate_gate(metrics, max_mape=5.0, baseline_mape=None)
    check(not all(item["passed"] for item in gate_fail), "gate fails when MAPE exceeds max")
    regression_fail = evaluate_gate(metrics, max_mape=35.0, baseline_mape=6.0)
    check(
        not all(item["passed"] for item in regression_fail),
        "gate fails when MAPE regresses by >3 points",
    )

    check(parse_number("1,200 kcal", "x", 1) == 1200.0, "number parser accepts commas/units")
    check(parse_bool("yes", "weighed", 1) is True, "boolean parser accepts yes")
    check(parse_bool("false", "weighed", 1) is False, "boolean parser accepts false")

    with tempfile.TemporaryDirectory(prefix="gramlens-eval-") as temp:
        temp_path = Path(temp)
        predictions_path = temp_path / "predictions.csv"
        gold_path = temp_path / "gold.csv"
        predictions_path.write_text(
            "meal_id,predicted_kcal,actual_kcal\ns1,110,100\ns2,180,200\ns3,360,300\ns4,400,400\n",
            encoding="utf-8",
        )
        gold_path.write_text(
            "meal_id,date,dish,component,grams,weighed,source,oil_g,notes\n"
            "s1,2026-12-06,test,rice,100,true,curated,0,synthetic\n"
            "s2,2026-12-06,test,dal,100,true,curated,0,synthetic\n"
            "s3,2026-12-06,test,roti,100,false,curated,0,synthetic\n"
            "s4,2026-12-06,test,idli,100,false,curated,0,synthetic\n",
            encoding="utf-8",
        )
        predictions, load_warnings = load_predictions(predictions_path)
        gold, gold_warnings = load_gold(gold_path)
        check(
            len(predictions) == 4 and len(gold) == 4, "CSV loaders read 4 predictions and 4 meals"
        )
        loaded_meals, _ = build_meals(predictions, gold, None, False, False)
        loaded_metrics = compute_metrics(loaded_meals, samples=500, seed=7)
        check(abs(loaded_metrics["mape"] - 10.0) < 1e-9, "CSV round-trip reproduces MAPE")
        check(not load_warnings and not gold_warnings, "synthetic CSVs load without warnings")

        baseline_path = temp_path / "baseline.json"
        baseline_path.write_text(
            '{"overall": {"mape": 8.5}, "weighed": {"mape": 9.5}}',
            encoding="utf-8",
        )
        check(load_baseline_mape(baseline_path) == 8.5, "baseline loader reads overall.mape")
        check(
            load_baseline_mape(baseline_path, "weighed") == 9.5,
            "baseline loader prefers weighed.mape when asked",
        )

    print_metrics("Self-test overall", metrics, samples=2000, seed=7)
    print(f"SELF-TEST PASSED: {checks} checks")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--predictions", type=Path, help="Predictions CSV (one row per meal)")
    parser.add_argument("--gold", type=Path, help="Gold manifest CSV (one row per component)")
    parser.add_argument(
        "--nutrition-db",
        type=Path,
        help="Read-only nutrition.db used to compute truth from the gold components",
    )
    parser.add_argument(
        "--gate", action="store_true", help="Enforce docs/EVAL.md MAPE/regression gate"
    )
    parser.add_argument(
        "--evidence",
        choices=sorted(EVIDENCE_LIMITS),
        default="vlm",
        help="Gate accuracy tier: scale=20%%, preset=25%%, vlm=35%% (default vlm)",
    )
    parser.add_argument("--max-mape", type=float, help="Override the evidence-tier MAPE ceiling")
    parser.add_argument("--baseline-json", type=Path, help="Checked-in baseline metrics JSON")
    parser.add_argument(
        "--gate-subset",
        choices=("auto", "all", "weighed"),
        default="auto",
        help="Gate sample: weighed when available (auto), all, or weighed",
    )
    parser.add_argument(
        "--bootstrap", type=int, default=10000, help="Bootstrap samples (default 10000)"
    )
    parser.add_argument("--seed", type=int, default=20261206, help="Bootstrap RNG seed")
    parser.add_argument(
        "--allow-missing", action="store_true", help="Evaluate the available subset"
    )
    parser.add_argument("--show-matches", action="store_true", help="Show FTS/alias match details")
    parser.add_argument("--json-out", type=Path, help="Write a machine-readable metrics report")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic checks and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        try:
            return run_self_test()
        except AssertionError as exc:
            print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
            return 1

    if not args.predictions:
        # `make eval` intentionally runs without private data. Without explicit
        # paths, demonstrate the metrics/gate on synthetic fixtures rather than
        # failing with argparse noise. Pass --predictions/--gold for real runs.
        print(
            "No --predictions supplied; running the synthetic self-test. "
            "Pass --predictions and --gold for a real evaluation.",
            file=sys.stderr,
        )
        try:
            return run_self_test()
        except AssertionError as exc:
            print(f"SELF-TEST FAILED: {exc}", file=sys.stderr)
            return 1
    if args.bootstrap <= 0:
        parser.error("--bootstrap must be > 0")
    if args.max_mape is not None and args.max_mape < 0:
        parser.error("--max-mape must be >= 0")

    matcher: NutritionMatcher | None = None
    try:
        predictions, warnings = load_predictions(args.predictions)
        gold = None
        if args.gold:
            gold, gold_warnings = load_gold(args.gold)
            warnings.extend(gold_warnings)
        else:
            missing_actuals = [
                meal_id for meal_id, row in predictions.items() if row["actual_kcal"] is None
            ]
            if missing_actuals:
                raise EvalError(
                    "predictions CSV has no actual_kcal for "
                    f"{len(missing_actuals)} meal(s); provide --gold + --nutrition-db"
                )
        if args.nutrition_db:
            matcher = NutritionMatcher(args.nutrition_db)
        meals, build_warnings = build_meals(
            predictions, gold, matcher, args.allow_missing, args.show_matches
        )
        warnings.extend(build_warnings)
        overall = compute_metrics(meals, args.bootstrap, args.seed)
        weighed = compute_metrics(subset(meals, True), args.bootstrap, args.seed)
        unweighed = compute_metrics(subset(meals, False), args.bootstrap, args.seed)
        macros = compute_macro_mae(meals)
    except (EvalError, OSError, sqlite3.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    finally:
        if matcher is not None:
            matcher.close()

    print("GramLens gold-set evaluation")
    print(f"  predictions: {args.predictions} ({len(predictions)} meals)")
    if args.gold:
        print(f"  gold:        {args.gold} ({len(gold or {})} meals, one row per component)")
    else:
        print("  gold:        not provided (using actual_kcal from predictions)")
    if args.nutrition_db:
        print(f"  nutrition:   {args.nutrition_db} (truth computed from components + oil)")
    print()

    if warnings:
        print(f"Warnings ({len(warnings)}):")
        for warning in warnings:
            print(f"  - {warning}")
        print()

    print_meal_table(meals)
    print()
    print_metrics("Overall", overall, args.bootstrap, args.seed)
    print()
    if weighed["n"]:
        print_metrics("Weighed meals", weighed, args.bootstrap, args.seed)
        print()
    if unweighed["n"]:
        print_metrics("Unweighed meals", unweighed, args.bootstrap, args.seed)
        print()
    print_macro_mae(macros)
    print()

    gate_report: dict[str, Any] | None = None
    gate_passed = True
    if args.gate:
        try:
            gate_meals, gate_label = resolve_gate_meals(meals, args.gate_subset)
        except EvalError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        gate_metrics = compute_metrics(gate_meals, args.bootstrap, args.seed)
        max_mape = args.max_mape if args.max_mape is not None else EVIDENCE_LIMITS[args.evidence]
        try:
            baseline_mape = (
                load_baseline_mape(
                    args.baseline_json, "weighed" if gate_label == "weighed" else "overall"
                )
                if args.baseline_json
                else None
            )
        except EvalError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2
        checks = evaluate_gate(gate_metrics, max_mape, baseline_mape)
        gate_passed = all(check["passed"] for check in checks)
        gate_report = {
            "sample": gate_label,
            "n": gate_metrics["n"],
            "mape": gate_metrics["mape"],
            "evidence": args.evidence,
            "max_mape": max_mape,
            "baseline_mape": baseline_mape,
            "regression_limit": REGRESSION_LIMIT,
            "checks": checks,
            "passed": gate_passed,
        }
        print(f"Gate sample: {gate_label} (n={gate_metrics['n']})")
        if gate_metrics["n"] < 10:
            print(
                "  note: fewer than 10 meals; docs/EVAL.md recommends 30-50 meals "
                "(10 held out) for gate claims"
            )
        for check in checks:
            status = "PASS" if check["passed"] else "FAIL"
            if check["name"] == "max_mape":
                print(
                    f"  calorie MAPE {fmt(check['value'], 2, '%')} <= "
                    f"{check['limit']:.1f}% (evidence={args.evidence}) [{status}]"
                )
            elif check["name"] == "regression":
                print(f"  regression check: {check['detail']} [{status}]")
            else:
                print(f"  {check['name']}: {check.get('detail', '')} [{status}]")
        print(f"RESULT: {'PASS' if gate_passed else 'FAIL'}")
        print()

    if args.json_out:
        report = {
            "generated_at": utc_now(),
            "inputs": {
                "predictions": str(args.predictions),
                "gold": str(args.gold) if args.gold else None,
                "nutrition_db": str(args.nutrition_db) if args.nutrition_db else None,
            },
            "bootstrap": {"samples": args.bootstrap, "seed": args.seed, "ci_level": 0.95},
            "n_predictions": len(predictions),
            "n_meals_evaluated": len(meals),
            "meal_rows": [
                {
                    "meal_id": meal["meal_id"],
                    "date": meal["date"],
                    "predicted_kcal": round(meal["predicted_kcal"], 3),
                    "actual_kcal": round(meal["actual_kcal"], 3),
                    "error_kcal": round(meal["error_kcal"], 3),
                    "ape_pct": round(meal["ape_pct"], 4),
                    "weighed": meal["weighed"],
                    "actual_source": meal["actual_source"],
                }
                for meal in meals
            ],
            "overall": overall,
            "weighed": weighed,
            "unweighed": unweighed,
            "macro_mae": macros,
            "warnings": warnings,
            "gate": gate_report,
        }
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"JSON report: {args.json_out}")

    if args.gate and not gate_passed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
