#!/usr/bin/env python3
"""Convert a USDA FoodData Central CSV download into a GramLens builder input.

This script does **not** download anything and needs no API key. Download a
Foundation or Survey (FNDDS) CSV bundle from https://fdc.nal.usda.gov/download-datasets
yourself, extract it, then point ``--csv-dir`` at the extracted folder.

What it does
------------
* Reads ``food.csv``, ``food_nutrient.csv``, ``nutrient.csv``,
  ``food_category.csv``, ``food_portion.csv`` and ``measure_unit.csv``.
* Normalizes the FDC nutrient IDs used by GramLens to per-100 g values.
  Both the modern IDs (energy 1008 / 2047 / 2048, protein 1003, carbs 1005,
  fat 1004, fiber 1079, sugar 2000, sodium 1093, saturated fat 1258, trans fat
  1257, cholesterol 1253) and the legacy nutrient numbers used by FNDDS
  (energy 208, protein 203, carbs 205, fat 204, fiber 291, sugar 269,
  sodium 307, saturated fat 606, trans fat 605, cholesterol 601) are mapped.
* Generates search aliases from the USDA description (head noun, head +
  qualifier, common preparation phrasing) so "bread" can reach
  "Bread, whole-wheat, commercially prepared" without an exact-name match.
* Applies QA: required macros, plausible ranges, and ``4P+4C+9F`` within 20%.
  Rows that fail are skipped and counted, not silently passed to the database.
* Writes a JSON file in the same shape as ``data/public/indian_staples.json``,
  which ``scripts/build_nutrition_db.py`` can merge with the curated dataset.

Licensing
---------
USDA FoodData Central is public domain / CC0. Attribution:
"U.S. Department of Agriculture, Agricultural Research Service. FoodData
Central, 2019. fdc.nal.usda.gov."

Keep the downloaded CSVs in a local build directory (default ``data/build/``);
they are not committed. The generated broad JSON is merged and gzipped into
``data/public/usda_broad.json.gz`` by ``scripts/merge_usda_broad.py`` (CC0, with
provenance), which is the only USDA bulk artifact this repository ships.

Usage
-----
    python3 scripts/import_usda.py \
        --csv-dir ~/Downloads/FoodData_Central_foundation_food_csv_2025-04-24
    python3 scripts/import_usda.py --csv-dir ./fdc --data-type survey \
        --out data/build/usda_survey.json
    python3 scripts/build_nutrition_db.py \
        --input data/public/indian_staples.json --input data/build/usda_foods.json
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import statistics
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "build" / "usda_foods.json"

# canonical GramLens field -> (FDC nutrient ids in priority order, target unit)
# The second id in each group is FNDDS' legacy nutrient number.  FNDDS food.csv
# rows expose those numbers, while SR Legacy and Foundation use the modern ids.
NUTRIENTS: dict[str, tuple[tuple[str, ...], str]] = {
    "energy_kcal": (("1008", "208", "2047", "2048", "1062"), "kcal"),
    "protein_g": (("1003", "203"), "g"),
    "carb_g": (("1005", "205"), "g"),
    "fat_g": (("1004", "204"), "g"),
    "fiber_g": (("1079", "291"), "g"),
    "sugar_g": (("2000", "269"), "g"),
    "sodium_mg": (("1093", "307"), "mg"),
    "sat_fat_g": (("1258", "606"), "g"),
    "trans_fat_g": (("1257", "605"), "g"),
    "cholesterol_mg": (("1253", "601"), "mg"),
}
REQUIRED = ("energy_kcal", "protein_g", "carb_g", "fat_g")
LIMITS = {
    "energy_kcal": (0.0, 900.0),
    "protein_g": (0.0, 100.0),
    "carb_g": (0.0, 100.0),
    "fat_g": (0.0, 100.0),
    "fiber_g": (0.0, 100.0),
    "sugar_g": (0.0, 100.0),
    "sodium_mg": (0.0, 50_000.0),
    "sat_fat_g": (0.0, 100.0),
    "trans_fat_g": (0.0, 100.0),
    "cholesterol_mg": (0.0, 5000.0),
}
ENERGY_TOLERANCE_PCT = 20.0
ATTRIBUTION = (
    "U.S. Department of Agriculture, Agricultural Research Service. "
    "FoodData Central, 2019. fdc.nal.usda.gov."
)


def norm_header(value: str) -> str:
    return re.sub(r"[\W_]+", "_", value.strip().casefold()).strip("_")


def parse_float(value: Any) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number


def normalize_unit(value: str | None) -> str:
    if not value:
        return ""
    return value.replace("μ", "µ").strip().casefold()


def convert_amount(value: float, unit: str | None, target: str) -> float:
    source = normalize_unit(unit)
    if target == "kcal":
        if source == "kj":
            return value / 4.184
        return value  # kcal or unknown, assume kcal
    if target == "g":
        if source == "mg":
            return value / 1000.0
        if source in {"µg", "ug", "mcg"}:
            return value / 1_000_000.0
        if source == "kg":
            return value * 1000.0
        return value  # g or unknown
    if target == "mg":
        if source == "g":
            return value * 1000.0
        if source in {"µg", "ug", "mcg"}:
            return value / 1000.0
        return value  # mg or unknown
    return value


def locate(root: Path, name: str) -> Path | None:
    direct = root / name
    if direct.is_file():
        return direct
    matches = sorted(root.glob(f"*/{name}"))
    if matches:
        return matches[0]
    matches = sorted(root.glob(f"*/*/{name}"))
    if matches:
        return matches[0]
    return None


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit(f"{path}: missing header row")
        rows: list[dict[str, str]] = []
        for raw in reader:
            row: dict[str, str] = {}
            for key, value in raw.items():
                if key is not None:
                    row[norm_header(key)] = (value or "").strip()
            rows.append(row)
    return rows


def infer_state_preparation(description: str) -> tuple[str | None, str | None]:
    text = description.casefold()
    if re.search(r"\b(raw|uncooked)\b", text):
        return "raw", "raw"
    for preparation in (
        "boiled",
        "steamed",
        "roasted",
        "baked",
        "fried",
        "grilled",
        "cooked",
        "canned",
    ):
        if re.search(rf"\b{preparation}\b", text):
            return "cooked", preparation
    return None, None


_PAREN = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_NOISE_PHRASES = re.compile(
    r"\b(?:"
    r"ns as to [^,]*|nfs|not further specified|as packaged|as purchased|"
    r"commercially prepared|ready-to-eat|unprepared|"
    r"with salt|without salt|"
    r"includes? [^,]*|from [^,]*"
    r")\b",
    re.IGNORECASE,
)
_ALIAS_SPLIT = re.compile(r"\s+(?:or|and/or)\s+", re.IGNORECASE)
_GENERIC_QUALIFIERS = {
    "fresh",
    "frozen",
    "canned",
    "cooked",
    "raw",
    "unprepared",
    "prepared",
    "dry",
    "liquid",
    "solid",
    "plain",
    "regular",
    "whole",
    "enriched",
    "all grades",
    "choice",
    "select",
    "meat only",
    "separable lean only",
    "composite of trimmed retail cuts",
}


def _clean_description(description: str) -> str:
    text = _PAREN.sub(" ", description or "")
    text = text.replace("&", " and ")
    text = _NOISE_PHRASES.sub(" ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip(" ,;:-")


def _alias_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def name_aliases(description: str) -> list[str]:
    """Derive searchable aliases from a USDA description.

    USDA names are comma-structured: ``Bread, whole-wheat, commercially
    prepared`` means head ``bread`` + qualifier ``whole-wheat``.  We generate
    both orders ("whole wheat bread" and "bread whole wheat") plus common
    preparation phrasings so the matcher is not hostage to exact punctuation.
    Aliases are search metadata only; the network's display name is never
    changed.
    """

    cleaned = _clean_description(description)
    if not cleaned:
        return []
    parts = [part.strip(" ,;:-") for part in cleaned.split(",") if part.strip(" ,;:-")]
    base = parts[0] if parts else cleaned
    candidates: list[str] = [cleaned, base]

    # Expand "chappatti or roti" style alternatives before composing aliases.
    # Only "chappatti or roti" style alternatives are useful on their own.
    # A qualifier such as "hamburger" in "Pickle relish, hamburger" must not
    # become an alias for the relish.
    variants: list[str] = []
    for part in parts:
        pieces = [piece.strip() for piece in _ALIAS_SPLIT.split(part) if piece.strip()]
        if len(pieces) < 2:
            continue
        for piece in pieces:
            if piece.casefold() in _GENERIC_QUALIFIERS:
                continue
            if re.search(r"[a-z]", piece, re.IGNORECASE):
                variants.append(piece)
    if variants:
        candidates.extend(variants)

    meaningful = [
        part
        for part in parts[1:]
        if part.casefold() not in _GENERIC_QUALIFIERS and len(part) >= 3
    ]
    if meaningful:
        first = meaningful[0]
        candidates.extend(
            [
                f"{first} {base}",
                f"{base} {first}",
            ]
        )
        # "chicken breast" needs the protein + cut, not the breed qualifier.
        for part in meaningful[1:3]:
            candidates.extend([f"{base} {part}", f"{part} {base}"])
        candidates.append(" ".join([base, *meaningful[:3]]))

    # Preparation words at the end often matter more than the breed/cut list:
    # "Egg, whole, cooked, hard-boiled" should still reach "boiled egg".
    prep = infer_state_preparation(description)[1]
    if prep and base and prep.casefold() not in base.casefold():
        candidates.append(f"{prep} {base}")
        candidates.append(f"{base} {prep}")

    aliases: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        clean = re.sub(r"\s+", " ", candidate).strip(" ,;:-")
        key = _alias_key(clean)
        if not key or key in seen:
            continue
        # Single generic words are useful for broad searches ("bread", "rice")
        # but avoid numeric or one/two character noise.
        if len(key) < 3:
            continue
        seen.add(key)
        aliases.append(clean)
        if len(aliases) >= 12:
            break
    return aliases


def load_measure_units(root: Path) -> dict[str, str]:
    path = locate(root, "measure_unit.csv")
    units: dict[str, str] = {}
    if not path:
        return units
    for row in read_rows(path):
        unit_id = row.get("id", "")
        label = row.get("abbreviation") or row.get("name") or ""
        if unit_id:
            units[unit_id] = label
    return units


def load_categories(root: Path) -> dict[str, str]:
    """Load food categories from SR/Foundation or FNDDS exports.

    SR Legacy and Foundation use ``food_category.csv`` (id/description).
    FNDDS uses ``wweia_food_category.csv`` (wweia_food_category/description).
    """

    categories: dict[str, str] = {}
    path = locate(root, "food_category.csv")
    if path:
        for row in read_rows(path):
            category_id = row.get("id", "")
            description = row.get("description", "")
            if category_id and description:
                categories[category_id] = description
    wweia = locate(root, "wweia_food_category.csv")
    if wweia:
        for row in read_rows(wweia):
            category_id = row.get("wweia_food_category", "")
            description = row.get("wweia_food_category_description", "")
            if category_id and description:
                categories[category_id] = description
    return categories


def load_portions(root: Path, measure_units: dict[str, str]) -> dict[str, list[dict[str, Any]]]:
    path = locate(root, "food_portion.csv")
    portions: dict[str, list[dict[str, Any]]] = {}
    if not path:
        return portions
    for row in read_rows(path):
        fdc_id = row.get("fdc_id", "")
        grams = parse_float(row.get("gram_weight"))
        if not fdc_id or grams is None or not 0.1 <= grams <= 2000.0:
            continue
        amount = parse_float(row.get("amount")) or 1.0
        description = row.get("portion_description") or row.get("modifier") or ""
        unit = (
            row.get("modifier")
            or measure_units.get(row.get("measure_unit_id", ""), "")
            or description
            or "portion"
        )
        unit = unit.strip()[:40] or "portion"
        bucket = portions.setdefault(fdc_id, [])
        if len(bucket) >= 4:
            continue
        if any(existing["unit"].casefold() == unit.casefold() for existing in bucket):
            continue
        bucket.append(
            {
                "unit": unit,
                "grams": round(grams, 1),
                "description": f"{amount:g} {description or unit}".strip(),
            }
        )
    return portions


def load_nutrient_units(root: Path) -> dict[str, tuple[str, str]]:
    path = locate(root, "nutrient.csv")
    units: dict[str, tuple[str, str]] = {}
    if not path:
        return units
    for row in read_rows(path):
        nutrient_id = row.get("id", "")
        if nutrient_id:
            units[nutrient_id] = (row.get("name", ""), row.get("unit_name", ""))
    return units


def load_food_nutrients(
    root: Path,
    wanted_ids: set[str],
    nutrient_units: dict[str, tuple[str, str]],
) -> tuple[dict[str, dict[str, float]], Counter[str]]:
    path = locate(root, "food_nutrient.csv")
    if not path:
        raise SystemExit(f"{root}: food_nutrient.csv not found")

    id_lookup: dict[str, tuple[str, str, int]] = {}
    for field, (ids, target) in NUTRIENTS.items():
        for priority, nutrient_id in enumerate(ids):
            id_lookup[nutrient_id] = (field, target, priority)

    values_by_food: dict[str, dict[str, float]] = {}
    energies_by_food: dict[str, dict[int, float]] = {}
    skipped = Counter()
    unknown_units: set[str] = set()

    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise SystemExit(f"{path}: missing header row")
        for raw in reader:
            row = {norm_header(key): (value or "").strip() for key, value in raw.items() if key}
            fdc_id = row.get("fdc_id", "")
            if fdc_id not in wanted_ids:
                continue
            nutrient_id = row.get("nutrient_id", "")
            if nutrient_id.endswith(".0"):
                nutrient_id = nutrient_id[:-2]
            mapping = id_lookup.get(nutrient_id)
            if mapping is None:
                continue
            field, target, priority = mapping
            amount = parse_float(row.get("amount"))
            if amount is None or amount < 0:
                continue
            unit = nutrient_units.get(nutrient_id, ("", ""))[1]
            if not unit and nutrient_id == "1062":
                unit = "kJ"  # known FDC energy-in-kJ nutrient; convert even without nutrient.csv
            if unit and normalize_unit(unit) not in {
                "g",
                "mg",
                "µg",
                "ug",
                "mcg",
                "kg",
                "kcal",
                "kj",
            }:
                unknown_units.add(unit)
            converted = convert_amount(amount, unit, target)
            if field == "energy_kcal":
                energies = energies_by_food.setdefault(fdc_id, {})
                if priority not in energies:
                    energies[priority] = converted
                else:
                    skipped["duplicate_nutrient"] += 1
                continue
            food_values = values_by_food.setdefault(fdc_id, {})
            if field in food_values:
                skipped["duplicate_nutrient"] += 1
                continue
            food_values[field] = converted

    for fdc_id, energies in energies_by_food.items():
        for priority in sorted(energies):
            values_by_food.setdefault(fdc_id, {})["energy_kcal"] = energies[priority]
            break

    if unknown_units:
        print(f"note: unhandled nutrient units treated as the target unit: {sorted(unknown_units)}")
    return values_by_food, skipped


def build_records(
    foods: list[dict[str, str]],
    categories: dict[str, str],
    portions: dict[str, list[dict[str, Any]]],
    nutrient_values: dict[str, dict[str, float]],
    limit: int | None,
) -> tuple[list[dict[str, Any]], Counter[str], list[dict[str, Any]], list[float]]:
    records: list[dict[str, Any]] = []
    skipped = Counter()
    outliers: list[dict[str, Any]] = []
    deviations: list[float] = []
    seen_fdc_ids: set[str] = set()

    for food in foods:
        fdc_id = food.get("fdc_id", "")
        description = food.get("description", "").strip()
        data_type = food.get("data_type", "").strip()
        if not fdc_id:
            skipped["missing_fdc_id"] += 1
            continue
        if fdc_id in seen_fdc_ids:
            skipped["duplicate_fdc_id"] += 1
            continue
        seen_fdc_ids.add(fdc_id)
        if not description:
            skipped["missing_description"] += 1
            continue

        values = dict(nutrient_values.get(fdc_id, {}))
        if not values:
            skipped["missing_nutrients"] += 1
            continue
        missing = [field for field in REQUIRED if field not in values]
        if missing:
            skipped["missing_required"] += 1
            continue
        kcal = values["energy_kcal"]
        atwater = 4.0 * values["protein_g"] + 4.0 * values["carb_g"] + 9.0 * values["fat_g"]
        deviation = abs(kcal - atwater) / max(kcal, 1.0) * 100.0
        deviations.append(deviation)
        # Atwater overestimates low-energy, high-fiber vegetables: a 6 kcal
        # absolute error is 28% of spinach but irrelevant in a meal. Judge
        # small values on a 12 kcal absolute error so they are not discarded.
        allowed_kcal = max(kcal * ENERGY_TOLERANCE_PCT / 100.0, 12.0)
        if abs(kcal - atwater) > allowed_kcal:
            skipped["energy_identity"] += 1
            if len(outliers) < 8:
                outliers.append(
                    {
                        "fdc_id": fdc_id,
                        "description": description,
                        "energy_kcal": round(kcal, 1),
                        "atwater_kcal": round(atwater, 1),
                        "diff_pct": round(deviation, 1),
                    }
                )
            continue

        range_bad = False
        for field, value in values.items():
            low, high = LIMITS[field]
            if not low <= value <= high:
                skipped["range"] += 1
                range_bad = True
                break
        if range_bad:
            continue

        category = categories.get(food.get("food_category_id", ""), "")
        state, preparation = infer_state_preparation(description)
        food_portions = portions.get(fdc_id, [])
        if not food_portions:
            food_portions = [
                {
                    "unit": "serving",
                    "grams": 100.0,
                    "description": "Reference 100 g",
                }
            ]
        serving_size = food_portions[0]["grams"]

        rounded = {
            field: round(
                value, 2 if field not in {"energy_kcal", "sodium_mg", "cholesterol_mg"} else 1
            )
            for field, value in values.items()
        }
        # Survey/FNDDS rows are as-eaten mixed dishes: the published value
        # already includes cooking fat, so Stage 3 must not add another
        # standard-oil delta on top.  Raw foods have no oil; other cooked
        # single foods stay unknown and rely on the Stage 1 gravy signal.
        if data_type.casefold() == "survey_fndds_food":
            oil_basis = "included"
        elif state == "raw":
            oil_basis = "none"
        elif preparation in {"fried", "sauteed", "roasted", "baked", "grilled"}:
            # The published as-eaten value already reflects cooking fat.
            oil_basis = "included"
        else:
            # Boiled/steamed/plain cooked foods are not cooked in an unknown
            # amount of fat; do not let Stage 3 add a phantom oil delta.
            oil_basis = "none"
        confidence = {
            "foundation_food": 0.95,
            "sr_legacy_food": 0.92,
            "survey_fndds_food": 0.88,
        }.get(data_type.casefold(), 0.9)
        record = {
            "id": f"usda:{fdc_id}",
            "source_id": fdc_id,
            "name": description,
            "category": category or None,
            "description": f"USDA FoodData Central: {description}",
            "aliases": name_aliases(description),
            "state": state,
            "preparation": preparation,
            "gravy": "none",
            "serving_size_g": serving_size,
            "density_g_ml": None,
            "edible_portion": 1.0,
            "per_100g": rounded,
            "baseline_oil_g_per_100g": 0.0,
            "oil_basis": oil_basis,
            "portions": food_portions,
            "allergens": [],
            "confidence": confidence,
            "source": "usda",
            "license": "CC0-1.0",
            "source_url": f"https://fdc.nal.usda.gov/food-details/{fdc_id}/nutrients",
            "note": (
                f"Imported from USDA FoodData Central ({data_type or 'unknown data type'}). "
                "Per 100 g as published. oil_basis=included for as-eaten FNDDS dishes "
                "and fried/roasted/baked foods; none for raw, boiled, steamed, or plain "
                "cooked foods. Review before use."
            ),
            "kind": "food",
        }
        records.append(record)
        if limit is not None and len(records) >= limit:
            skipped["limit"] += 1
            break

    return records, skipped, outliers, deviations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--csv-dir", type=Path, required=True, help="Extracted FDC CSV folder")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output JSON path")
    parser.add_argument(
        "--data-type",
        default="foundation,survey",
        help="Comma-separated data_type substrings, or 'all' (default: foundation,survey)",
    )
    parser.add_argument("--limit", type=int, help="Keep at most N foods (smoke tests)")
    parser.add_argument(
        "--fdc-ids",
        help="Comma-separated FDC ids to keep (useful for a curated subset)",
    )
    parser.add_argument(
        "--snapshot", help="Snapshot label, e.g. 2025-04-24 (inferred from folder name)"
    )
    parser.add_argument("--dry-run", action="store_true", help="Do not write the JSON output")
    args = parser.parse_args(argv)

    csv_dir = args.csv_dir.expanduser().resolve()
    if not csv_dir.is_dir():
        print(f"ERROR: CSV directory not found: {csv_dir}", file=sys.stderr)
        return 2
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be > 0")

    food_path = locate(csv_dir, "food.csv")
    if not food_path:
        print(f"ERROR: food.csv not found under {csv_dir}", file=sys.stderr)
        return 2

    wanted_types = [item.strip().casefold() for item in args.data_type.split(",") if item.strip()]
    if not wanted_types:
        parser.error("--data-type must not be empty")
    all_foods = read_rows(food_path)
    if "all" in wanted_types:
        foods = all_foods
    else:
        foods = [
            row
            for row in all_foods
            if any(token in row.get("data_type", "").casefold() for token in wanted_types)
        ]
    if not foods:
        found = sorted({row.get("data_type", "") for row in all_foods})
        print(
            f"ERROR: no foods matched data types {wanted_types}; found {found}",
            file=sys.stderr,
        )
        return 2

    if args.fdc_ids:
        wanted_ids = {item.strip() for item in args.fdc_ids.split(",") if item.strip()}
        foods = [row for row in foods if str(row.get("fdc_id", "")).strip() in wanted_ids]
        if not foods:
            print(
                f"ERROR: none of the requested FDC ids matched data types {wanted_types}",
                file=sys.stderr,
            )
            return 2

    wanted_ids = {row.get("fdc_id", "") for row in foods if row.get("fdc_id")}
    categories = load_categories(csv_dir)
    measure_units = load_measure_units(csv_dir)
    portions = load_portions(csv_dir, measure_units)
    nutrient_units = load_nutrient_units(csv_dir)
    nutrient_values, nutrient_skips = load_food_nutrients(csv_dir, wanted_ids, nutrient_units)
    records, skipped, outliers, deviations = build_records(
        foods, categories, portions, nutrient_values, args.limit
    )
    skipped.update(nutrient_skips)

    if not records:
        print("ERROR: no USDA foods survived QA; nothing written.", file=sys.stderr)
        for reason, count in skipped.most_common():
            print(f"  {reason}: {count}", file=sys.stderr)
        return 1

    snapshot = args.snapshot
    if not snapshot:
        match = re.search(r"(\d{4}-\d{2}-\d{2})", csv_dir.name)
        snapshot = match.group(1) if match else "unknown"
    version = f"fdc-{snapshot}"
    data_types = sorted({row.get("data_type", "") for row in foods if row.get("data_type")})
    payload = {
        "schema_version": "1.0.0",
        "dataset": {
            "name": "usda_fooddata_central",
            "title": "USDA FoodData Central Foundation/Survey import",
            "version": version,
            "source": "usda",
            "license": "CC0-1.0",
            "created_at": date.today().isoformat(),
            "description": (
                "Per-100 g rows derived from a local USDA FoodData Central CSV download. "
                "This is a derived build artifact, not a USDA-distributed file."
            ),
            "disclaimer": (
                "USDA FoodData Central is public domain (CC0). Values are as published by USDA; "
                "this derived import is not endorsed by USDA. Verify preparation/state and oil "
                "basis before using a row for cooking math."
            ),
            "provenance": ATTRIBUTION,
            "notes": [
                f"Data types: {', '.join(data_types) or 'unknown'}",
                f"Source folder: {csv_dir.name}",
                "Generated by scripts/import_usda.py; do not commit the source CSVs.",
                "oil_basis: none for descriptions that look raw, unknown otherwise.",
            ],
        },
        "foods": records,
        "recipes": [],
    }

    if not args.dry_run:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    print("USDA FoodData Central import")
    print(f"  csv dir:    {csv_dir}")
    print(f"  data types: {', '.join(data_types)}")
    print(f"  foods read: {len(all_foods)} ({len(foods)} matched the type filter)")
    print(f"  kept:       {len(records)}")
    print(
        "  skipped:    "
        + (", ".join(f"{reason}={count}" for reason, count in skipped.most_common()) or "none")
    )
    if deviations:
        print(
            "  energy 4P+4C+9F deviation: "
            f"median={statistics.median(deviations):.1f}% "
            f"max={max(deviations):.1f}% (reject >{ENERGY_TOLERANCE_PCT:g}%)"
        )
    if outliers:
        print("  energy outliers (skipped):")
        for outlier in outliers:
            print(
                f"    usda:{outlier['fdc_id']} {outlier['description'][:60]!r}: "
                f"{outlier['energy_kcal']} kcal vs {outlier['atwater_kcal']} kcal "
                f"({outlier['diff_pct']}%)"
            )
    if args.dry_run:
        print("  dry run: no file written")
    else:
        print(f"  wrote:      {args.out}")
        print(
            "  next:       uv run python scripts/build_nutrition_db.py "
            f"--input data/public/indian_staples.json --input {args.out}"
        )
    print(
        "  note:       do not commit USDA CSV downloads or large derived JSON; "
        "data/build is a local artifact."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
