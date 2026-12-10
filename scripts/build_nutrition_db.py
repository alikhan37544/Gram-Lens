#!/usr/bin/env python3
"""Build the read-only GramLens nutrition database from curated JSON.

The output follows the nutrition.db schema in docs/DB.md, plus a one-row
``manifest`` table. The build is intentionally strict: serious QA problems abort
the build instead of producing a silently broken database.

Usage::

    python3 scripts/build_nutrition_db.py
    python3 scripts/build_nutrition_db.py --input data/public/indian_staples.json
    python3 scripts/build_nutrition_db.py --input curated.json --input usda.json \
        --out data/nutrition.db
Design notes
------------
* Public/CC0 inputs only. Paths under ``data/private/`` are rejected so INDB/IFCT
  or other private data can never be baked into the shipped database.
* Composite dishes are stored twice on purpose: once in ``recipes`` (the recipe
  and oil authority) and once as a searchable mirror row in ``foods`` so the
  contract's ``foods_fts`` index can retrieve them. Mirrored rows use the same
  ``recipe:...`` id as the recipe.
* ``docs/DB.md``'s ``foods`` table has no oil columns. Food-level oil fields are
  still validated in JSON, but only recipe oil fields are persisted. Plain foods
  are ``oil_basis=none`` with a zero baseline; pure fats (ghee, mustard oil) are
  ``oil_basis=included`` with a 100 g/100 g baseline so Stage 3 cannot add oil
  twice.
* The database is built in a temp file, checked, VACUUMed, then atomically
  renamed. Journal mode stays DELETE (no WAL sidecars) for read-only use.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUTS = [
    ROOT / "data" / "public" / "indian_staples.json",
    ROOT / "data" / "public" / "usda_core.json",
    ROOT / "data" / "public" / "usda_broad.json.gz",
]
DEFAULT_OUT = ROOT / "data" / "nutrition.db"
PRIVATE_DIR = (ROOT / "data" / "private").resolve()

OIL_BASES = {"included", "none", "unknown"}
REQUIRED_MACROS = ("energy_kcal", "protein_g", "carb_g", "fat_g")
OPTIONAL_MACROS = ("fiber_g", "sugar_g", "sodium_mg")
ALL_MACROS = REQUIRED_MACROS + OPTIONAL_MACROS

SCHEMA = """
CREATE TABLE foods (
  id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  source_id TEXT,
  name TEXT NOT NULL,
  brand TEXT,
  aliases_text TEXT,
  category TEXT,
  description TEXT,
  serving_size_g REAL,
  density_g_ml REAL,
  edible_portion REAL NOT NULL DEFAULT 1.0,
  state TEXT,
  preparation TEXT,
  energy_kcal_100g REAL,
  protein_g_100g REAL,
  carb_g_100g REAL,
  fat_g_100g REAL,
  fiber_g_100g REAL,
  sugar_g_100g REAL,
  sodium_mg_100g REAL,
  sat_fat_g_100g REAL,
  trans_fat_g_100g REAL,
  cholesterol_mg_100g REAL,
  micros_json TEXT,
  allergens_json TEXT,
  source_url TEXT,
  license TEXT,
  confidence REAL,
  baseline_oil_g_per_100g REAL NOT NULL DEFAULT 0,
  oil_basis TEXT NOT NULL DEFAULT 'unknown',
  updated_at TEXT
);
CREATE INDEX idx_foods_name ON foods(name);
CREATE INDEX idx_foods_brand ON foods(brand);
CREATE INDEX idx_foods_source ON foods(source, source_id);

CREATE TABLE food_aliases (
  food_id TEXT NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
  alias TEXT NOT NULL,
  lang TEXT,
  script TEXT,
  source TEXT
);
CREATE INDEX idx_food_aliases_alias ON food_aliases(alias);

CREATE TABLE food_portions (
  id TEXT PRIMARY KEY,
  food_id TEXT NOT NULL REFERENCES foods(id) ON DELETE CASCADE,
  unit TEXT NOT NULL,
  grams REAL,
  ml REAL,
  description TEXT,
  source TEXT
);
CREATE INDEX idx_portions_food ON food_portions(food_id);

CREATE TABLE recipes (
  id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  source_id TEXT,
  name TEXT NOT NULL,
  aliases_json TEXT,
  cuisine TEXT,
  region TEXT,
  serving_unit TEXT,
  serving_grams REAL,
  energy_kcal_100g REAL,
  protein_g_100g REAL,
  carb_g_100g REAL,
  fat_g_100g REAL,
  fiber_g_100g REAL,
  sodium_mg_100g REAL,
  baseline_oil_g_per_100g REAL,
  oil_basis TEXT NOT NULL DEFAULT 'included',
  ingredients_json TEXT,
  source_url TEXT,
  license TEXT,
  qa_json TEXT
);
CREATE INDEX idx_recipes_name ON recipes(name);

CREATE VIRTUAL TABLE foods_fts USING fts5(
  name, brand, aliases_text, content='foods', content_rowid='rowid'
);

CREATE TRIGGER foods_ai AFTER INSERT ON foods BEGIN
  INSERT INTO foods_fts(rowid, name, brand, aliases_text)
  VALUES (new.rowid, new.name, new.brand, new.aliases_text);
END;

CREATE TRIGGER foods_ad AFTER DELETE ON foods BEGIN
  INSERT INTO foods_fts(foods_fts, rowid, name, brand, aliases_text)
  VALUES ('delete', old.rowid, old.name, old.brand, old.aliases_text);
END;

CREATE TRIGGER foods_au AFTER UPDATE ON foods BEGIN
  INSERT INTO foods_fts(foods_fts, rowid, name, brand, aliases_text)
  VALUES ('delete', old.rowid, old.name, old.brand, old.aliases_text);
  INSERT INTO foods_fts(rowid, name, brand, aliases_text)
  VALUES (new.rowid, new.name, new.brand, new.aliases_text);
END;

CREATE TABLE manifest (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  source TEXT NOT NULL,
  version TEXT NOT NULL,
  built_at TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  inputs_json TEXT NOT NULL,
  counts_json TEXT NOT NULL,
  qa_json TEXT NOT NULL,
  notes TEXT
);
"""

EXTRA_INDEXES = """
CREATE INDEX idx_foods_category ON foods(category);
CREATE INDEX idx_food_aliases_food ON food_aliases(food_id);
CREATE INDEX idx_food_aliases_alias_nocase ON food_aliases(alias COLLATE NOCASE);
CREATE INDEX idx_portions_unit ON food_portions(food_id, unit);
CREATE INDEX idx_recipes_source ON recipes(source, source_id);
"""


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[\W_]+", " ", text, flags=re.UNICODE).strip()


def slugify(value: str) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return text or "portion"


def as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


class Issue:
    """One QA finding, kept as plain data for JSON output."""

    __slots__ = ("severity", "code", "record", "message")

    def __init__(self, severity: str, code: str, record: str, message: str) -> None:
        self.severity = severity
        self.code = code
        self.record = record
        self.message = message

    def as_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "record": self.record,
            "message": self.message,
        }

    def format(self) -> str:
        return f"[{self.severity}:{self.code}] {self.record}: {self.message}"


def load_inputs(
    paths: list[Path],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Load one or more JSON datasets.

    Accepted shapes:
      * ``{"dataset": {...}, "foods": [...], "recipes": [...]}``
      * ``{"foods": [...]}`` (recipes optional)
      * a bare list of records, each carrying ``kind`` = food|recipe.
    """
    records: list[dict[str, Any]] = []
    datasets: list[dict[str, Any]] = []
    inputs: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for path in paths:
        resolved = path.resolve()
        if _is_private_path(resolved):
            raise SystemExit(
                f"Refusing private input: {display_path(path)}. "
                "This builder is for public/CC0 data only (USDA, curated); "
                "INDB/IFCT must never be baked into the shipped nutrition.db."
            )
        if not resolved.is_file():
            raise SystemExit(f"Input not found: {path}")
        file_bytes = resolved.read_bytes()
        digest = hashlib.sha256(file_bytes).hexdigest()
        try:
            raw_bytes = gzip.decompress(file_bytes) if resolved.suffix == ".gz" else file_bytes
            payload = json.loads(raw_bytes.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Cannot parse {path}: {exc}") from exc

        meta: dict[str, Any] = {}
        section_records: list[tuple[str, dict[str, Any]]] = []
        if isinstance(payload, list):
            for item in payload:
                if not isinstance(item, dict):
                    raise SystemExit(f"{path}: list entries must be objects")
                kind = str(item.get("kind") or "food").lower()
                section_records.append((kind, item))
        elif isinstance(payload, dict):
            meta = payload.get("dataset") if isinstance(payload.get("dataset"), dict) else {}
            for key, kind in (("foods", "food"), ("recipes", "recipe")):
                section = payload.get(key, [])
                if section is None:
                    continue
                if not isinstance(section, list):
                    raise SystemExit(f"{path}: '{key}' must be a list")
                for item in section:
                    if not isinstance(item, dict):
                        raise SystemExit(f"{path}: '{key}' entries must be objects")
                    section_records.append((kind, item))
            unknown = set(payload) - {"schema_version", "dataset", "foods", "recipes"}
            if unknown:
                print(f"warning: {path}: ignoring unknown top-level keys: {sorted(unknown)}")
        else:
            raise SystemExit(f"{path}: top-level JSON must be an object or list")

        if not section_records:
            raise SystemExit(f"{path}: no foods or recipes found")

        for inferred_kind, item in section_records:
            record = dict(item)
            declared = str(record.get("kind") or inferred_kind).lower()
            if declared not in {"food", "recipe"}:
                raise SystemExit(f"{path}: invalid kind {declared!r}")
            if declared != inferred_kind:
                print(
                    f"warning: {path}: {record.get('id', record.get('name'))!r} declares "
                    f"kind={declared!r} but is in the {inferred_kind!r} section; using section"
                )
            record["kind"] = inferred_kind
            rid = record.get("id")
            if isinstance(rid, str):
                if rid in seen_ids:
                    raise SystemExit(f"{path}: duplicate id {rid!r} across inputs")
                seen_ids.add(rid)
            records.append(record)

        datasets.append(
            {
                "path": display_path(path),
                "sha256": digest,
                "bytes": len(file_bytes),
                "uncompressed_bytes": len(raw_bytes),
                "name": meta.get("name") or path.stem,
                "version": meta.get("version") or "unversioned",
                "title": meta.get("title") or path.stem,
                "source": meta.get("source") or "",
                "license": meta.get("license") or "",
                "description": meta.get("description") or "",
                "disclaimer": meta.get("disclaimer") or "",
                "notes": meta.get("notes") or [],
            }
        )
        inputs.append({"path": display_path(path), "sha256": digest, "bytes": len(raw_bytes)})

    return records, datasets, inputs


def _is_private_path(path: Path) -> bool:
    try:
        path.relative_to(PRIVATE_DIR)
        return True
    except ValueError:
        return False


def validate(
    records: list[dict[str, Any]], tolerance: float
) -> tuple[list[Issue], list[Issue], list[dict[str, Any]]]:
    errors: list[Issue] = []
    warnings: list[Issue] = []
    energy_checks: list[dict[str, Any]] = []

    ids: dict[str, str] = {}
    names: dict[tuple[str, str, str], tuple[str, str | None]] = {}
    for record in records:
        rid = record.get("id")
        name = record.get("name")
        kind = record.get("kind", "food")
        label = str(rid or name or "<unnamed>")

        def err(code: str, message: str, record: str = label) -> None:
            errors.append(Issue("error", code, record, message))

        def warn(code: str, message: str, record: str = label) -> None:
            warnings.append(Issue("warning", code, record, message))

        if not isinstance(rid, str) or not rid.strip():
            err("missing_id", "id is required and must be a non-empty string")
        elif rid in ids:
            err("duplicate_id", f"id duplicates {ids[rid]!r}")
        else:
            ids[rid] = label
            if not re.fullmatch(r"[a-z0-9][a-z0-9:_-]*", rid):
                warn("id_format", "id is not a lowercase slug (a-z, 0-9, ':', '_', '-')")

        if not isinstance(name, str) or not name.strip():
            err("missing_name", "name is required")
            name = "<unnamed>"
        else:
            name = name.strip()

        source = record.get("source")
        if not isinstance(source, str) or not source.strip():
            err("missing_source", "source is required")
            source = ""
        elif any(word in source.casefold() for word in ("indb", "ifct")):
            err(
                "private_source",
                "INDB/IFCT sources are private and cannot enter the public nutrition DB",
            )

        license_name = record.get("license")
        if not isinstance(license_name, str) or not license_name.strip():
            err("missing_license", "license is required")
            license_name = ""
        if source == "gramlens_curated" and license_name != "CC0-1.0":
            err("curated_license", "gramlens_curated rows must use license='CC0-1.0'")

        source_id = record.get("source_id")
        if source_id in (None, ""):
            warn("missing_source_id", "source_id is recommended for provenance")
        elif not isinstance(source_id, (str, int)):
            warn("bad_source_id", "source_id should be a string or integer")

        category = record.get("category")
        if source == "gramlens_curated" and (not isinstance(category, str) or not category.strip()):
            warn("missing_category", "category is missing")

        state = record.get("state")
        preparation = record.get("preparation")
        gravy = record.get("gravy")
        if source == "gramlens_curated":
            if not isinstance(state, str) or not state.strip():
                warn("missing_state", "state is recommended for curated rows")
            if not isinstance(preparation, str) or not preparation.strip():
                warn("missing_preparation", "preparation is recommended for curated rows")
            if not isinstance(gravy, str) or not gravy.strip():
                warn("missing_gravy", "gravy is recommended for curated rows")
            if not record.get("note"):
                warn("missing_note", "curated rows should carry an approximation note")

        source_url = record.get("source_url")
        if not isinstance(source_url, str):
            warn("bad_source_url", "source_url should be a string (may be empty)")
        elif source_url and not source_url.startswith(("http://", "https://")):
            warn("bad_source_url", "source_url should start with http:// or https://")

        confidence = as_float(record.get("confidence"))
        if confidence is None:
            warn("missing_confidence", "confidence is missing")
        elif not 0.0 <= confidence <= 1.0:
            err("confidence_range", "confidence must be between 0 and 1")

        per_100g = record.get("per_100g")
        if not isinstance(per_100g, dict):
            err("missing_per_100g", "per_100g object is required")
            per_100g = {}
        macros: dict[str, float] = {}
        for key in ALL_MACROS:
            raw = per_100g.get(key)
            value = as_float(raw)
            if value is None:
                if key in REQUIRED_MACROS:
                    err("missing_macro", f"per_100g.{key} is required")
                elif source == "gramlens_curated":
                    err("missing_macro", f"per_100g.{key} is required for curated rows")
                continue
            macros[key] = value

        limits = {
            "energy_kcal": (0.0, 900.0),
            "protein_g": (0.0, 100.0),
            "carb_g": (0.0, 100.0),
            "fat_g": (0.0, 100.0),
            "fiber_g": (0.0, 100.0),
            "sugar_g": (0.0, 100.0),
            "sodium_mg": (0.0, 50_000.0),
        }
        for key, value in macros.items():
            low, high = limits[key]
            if not low <= value <= high:
                err("macro_range", f"per_100g.{key}={value:g} outside plausible {low:g}-{high:g}")

        for key, high in (("sat_fat_g", 100.0), ("trans_fat_g", 100.0), ("cholesterol_mg", 5000.0)):
            value = as_float(per_100g.get(key))
            if value is not None and not 0.0 <= value <= high:
                err("micro_range", f"per_100g.{key}={value:g} outside plausible 0-{high:g}")

        edible = as_float(record.get("edible_portion"))
        if edible is None:
            edible = 1.0
        if not 0.0 < edible <= 1.0:
            err("edible_range", "edible_portion must be > 0 and <= 1")

        density = as_float(record.get("density_g_ml"))
        if record.get("density_g_ml") is not None and density is None:
            err("bad_density", "density_g_ml must be numeric or null")
        if density is not None and not 0.2 <= density <= 1.5:
            err("density_range", "density_g_ml outside plausible 0.2-1.5 g/ml")

        if kind == "recipe":
            serving = as_float(record.get("serving_grams"))
            if serving is None:
                err("missing_serving", "recipes require serving_grams")
            elif not 0.1 <= serving <= 2000.0:
                err("serving_range", "serving_grams outside plausible 0.1-2000 g")
            serving_unit = record.get("serving_unit")
            if not isinstance(serving_unit, str) or not serving_unit.strip():
                if source == "gramlens_curated":
                    err("missing_serving_unit", "recipes require serving_unit")
                else:
                    warn("missing_serving_unit", "serving_unit is missing")
            baseline = as_float(record.get("baseline_oil_g_per_100g"))
            if baseline is None:
                err("missing_oil", "recipes require baseline_oil_g_per_100g")
            elif not 0.0 <= baseline <= 100.0:
                err("oil_range", "baseline_oil_g_per_100g outside 0-100 g")
            if not record.get("ingredients"):
                warn("missing_ingredients", "recipe has no ingredient list")
        else:
            serving = as_float(record.get("serving_size_g"))
            if serving is None:
                if source == "gramlens_curated":
                    err("missing_serving", "curated foods require serving_size_g")
                else:
                    warn("missing_serving", "serving_size_g is missing")
            elif not 0.1 <= serving <= 2000.0:
                err("serving_range", "serving_size_g outside plausible 0.1-2000 g")
            baseline = as_float(record.get("baseline_oil_g_per_100g"))
            if baseline is None:
                if source == "gramlens_curated":
                    err("missing_oil", "curated foods require baseline_oil_g_per_100g (use 0)")
                else:
                    warn("missing_oil", "baseline_oil_g_per_100g missing; assuming 0")
                    baseline = 0.0
            elif not 0.0 <= baseline <= 100.0:
                err("oil_range", "baseline_oil_g_per_100g outside 0-100 g")

        oil_basis = record.get("oil_basis")
        if oil_basis not in OIL_BASES:
            err("bad_oil_basis", f"oil_basis must be one of {sorted(OIL_BASES)}, got {oil_basis!r}")
        else:
            if oil_basis == "none" and (baseline or 0.0) > 0.5:
                warn(
                    "oil_basis_mismatch", f"oil_basis=none but baseline oil is {baseline:g} g/100 g"
                )
            if oil_basis == "included" and (baseline or 0.0) <= 0.0:
                warn("oil_basis_mismatch", "oil_basis=included but baseline oil is 0 g/100 g")

        aliases = record.get("aliases")
        if aliases is None:
            aliases = []
        elif isinstance(aliases, str):
            warn("alias_format", "aliases should be a list; treating the string as one alias")
            aliases = [aliases]
        elif not isinstance(aliases, list):
            err("alias_format", "aliases must be a list")
            aliases = []
        cleaned_aliases: list[str] = []
        seen_aliases: set[str] = set()
        for alias in aliases:
            if not isinstance(alias, str) or not alias.strip():
                warn("alias_format", "ignoring a non-string/empty alias")
                continue
            normalized = alias.strip().casefold()
            if normalized in seen_aliases:
                warn("duplicate_alias", f"duplicate alias {alias!r}")
                continue
            seen_aliases.add(normalized)
            cleaned_aliases.append(alias.strip())
        if source == "gramlens_curated" and not cleaned_aliases:
            warn("missing_aliases", "curated rows should carry at least one alias")

        allergens = record.get("allergens", [])
        if not isinstance(allergens, list) or any(not isinstance(a, str) for a in allergens):
            warn("allergen_format", "allergens should be a list of strings")

        portions = record.get("portions") or []
        if not isinstance(portions, list):
            err("portion_format", "portions must be a list")
            portions = []
        seen_units: set[tuple[str, float]] = set()
        for portion in portions:
            if not isinstance(portion, dict):
                warn("portion_format", "ignoring non-object portion")
                continue
            unit = portion.get("unit")
            grams = as_float(portion.get("grams"))
            ml = as_float(portion.get("ml"))
            if not isinstance(unit, str) or not unit.strip():
                warn("portion_format", "portion missing unit")
                continue
            if grams is None and ml is None:
                warn("portion_format", f"portion {unit!r} has neither grams nor ml")
                continue
            if grams is not None and not 0.1 <= grams <= 2000.0:
                err("portion_range", f"portion {unit!r} grams outside 0.1-2000")
            if ml is not None and not 0.1 <= ml <= 2000.0:
                err("portion_range", f"portion {unit!r} ml outside 0.1-2000")
            key = (unit.casefold(), round(grams if grams is not None else -1.0, 2))
            if key in seen_units:
                warn("duplicate_portion", f"duplicate portion {unit!r}")
            seen_units.add(key)
            if grams is not None and ml is not None and density:
                expected = ml * density
                if abs(expected - grams) / max(grams, 1e-9) > 0.25:
                    warn(
                        "portion_density",
                        f"portion {unit!r}: {grams:g} g vs {ml:g} ml x {density:g} g/ml "
                        f"= {expected:.1f} g (>25% apart)",
                    )

        if kind == "recipe" and isinstance(record.get("serving_unit"), str):
            serving_unit = record["serving_unit"].strip().casefold()
            serving_g = as_float(record.get("serving_grams"))
            for portion in portions:
                if not isinstance(portion, dict):
                    continue
                if str(portion.get("unit", "")).strip().casefold() != serving_unit:
                    continue
                portion_g = as_float(portion.get("grams"))
                if portion_g and serving_g and abs(portion_g - serving_g) / serving_g > 0.10:
                    warn(
                        "serving_portion_mismatch",
                        f"serving_grams={serving_g:g} but the {serving_unit!r} portion is "
                        f"{portion_g:g} g",
                    )
                break

        serving_for_check = as_float(
            record.get("serving_grams") if kind == "recipe" else record.get("serving_size_g")
        )
        energy = macros.get("energy_kcal")
        if serving_for_check and energy:
            per_serving = energy * serving_for_check / 100.0
            if per_serving > 1200.0:
                warn("serving_energy", f"implied {per_serving:.0f} kcal per serving (>1200)")

        if all(key in macros for key in REQUIRED_MACROS):
            atwater = 4 * macros["protein_g"] + 4 * macros["carb_g"] + 9 * macros["fat_g"]
            kcal = macros["energy_kcal"]
            diff_kcal = abs(kcal - atwater)
            diff = diff_kcal / max(kcal, 1.0) * 100.0
            # Low-energy, high-fiber foods cannot satisfy a percentage-only
            # identity; allow 12 kcal before rejecting, and 2 kcal before
            # flagging for review.
            status = (
                "ok"
                if diff_kcal <= max(2.0, kcal * 0.10)
                else ("check" if diff_kcal <= max(12.0, kcal * tolerance / 100.0) else "fail")
            )
            energy_checks.append(
                {
                    "id": rid,
                    "name": name,
                    "kind": kind,
                    "energy_kcal": round(kcal, 2),
                    "atwater_kcal": round(atwater, 2),
                    "diff_kcal": round(diff_kcal, 2),
                    "diff_pct": round(diff, 2),
                    "tolerance_pct": tolerance,
                    "status": status,
                }
            )
            if status == "fail":
                err(
                    "energy_identity",
                    f"4P+4C+9F={atwater:.1f} kcal vs declared {kcal:.1f} kcal "
                    f"({diff:.1f}%, {diff_kcal:.1f} kcal > allowed)",
                )
            elif status == "check":
                warn(
                    "energy_identity",
                    f"4P+4C+9F={atwater:.1f} kcal vs declared {kcal:.1f} kcal "
                    f"({diff:.1f}%, {diff_kcal:.1f} kcal; within absolute tolerance)",
                )
        else:
            energy_checks.append(
                {
                    "id": rid,
                    "name": name,
                    "kind": kind,
                    "energy_kcal": macros.get("energy_kcal"),
                    "atwater_kcal": None,
                    "diff_pct": None,
                    "tolerance_pct": tolerance,
                    "status": "missing",
                }
            )

        name_key = (normalize_name(name), source.strip().casefold(), "")
        source_id_text = str(source_id) if source_id not in (None, "") else None
        if name_key in names:
            previous_label, previous_source_id = names[name_key]
            if source == "gramlens_curated" or (
                source_id_text is not None and source_id_text == previous_source_id
            ):
                err(
                    "duplicate_name", f"normalized name duplicates {previous_label!r} (same source)"
                )
            else:
                warn(
                    "duplicate_name",
                    f"normalized name also used by {previous_label!r} "
                    "(different source_id; search results may need disambiguation)",
                )
        else:
            names[name_key] = (label, source_id_text)

        # Non-fatal but useful: a recipe without a baseline oil is suspicious.
        if kind == "recipe" and oil_basis == "included" and (baseline or 0.0) <= 0.0:
            warn("recipe_oil_zero", "recipe says oil is included but baseline is 0 g/100 g")

    return errors, warnings, energy_checks


def make_description(record: dict[str, Any]) -> str | None:
    description = record.get("description")
    note = record.get("note")
    parts: list[str] = []
    if isinstance(description, str) and description.strip():
        parts.append(description.strip())
    if record.get("source") == "gramlens_curated" and isinstance(note, str) and note.strip():
        parts.append(f"QA note: {note.strip()}")
    return " ".join(parts) or None


def clean_aliases(record: dict[str, Any]) -> list[str]:
    aliases = record.get("aliases") or []
    if isinstance(aliases, str):
        aliases = [aliases]
    cleaned: list[str] = []
    seen: set[str] = set()
    for alias in aliases:
        if not isinstance(alias, str) or not alias.strip():
            continue
        key = alias.strip().casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(alias.strip())
    return cleaned


def food_row(record: dict[str, Any], built_at: str) -> tuple[Any, ...]:
    macros = record["per_100g"]
    kind = record["kind"]
    aliases = clean_aliases(record)
    description = make_description(record)
    if kind == "recipe":
        description = (description or "") + " Composite dish: recipe-level per-100g values."
        description = description.strip()
        serving = as_float(record.get("serving_grams"))
    else:
        serving = as_float(record.get("serving_size_g"))
    micros = record.get("micros")
    micros_json = json.dumps(micros, ensure_ascii=False) if micros else None
    allergens = record.get("allergens") or []
    allergens_json = json.dumps(allergens, ensure_ascii=False)
    return (
        record["id"],
        record["source"],
        str(record["source_id"]) if record.get("source_id") not in (None, "") else None,
        record["name"].strip(),
        record.get("brand") or None,
        # Commas occur inside USDA names ("Bread, whole-wheat").  A pipe keeps
        # aliases intact when the read path splits them again.
        " | ".join(aliases) if aliases else None,
        record.get("category") or None,
        description or None,
        serving,
        as_float(record.get("density_g_ml")),
        as_float(record.get("edible_portion")) or 1.0,
        record.get("state") or None,
        record.get("preparation") or None,
        macros.get("energy_kcal"),
        macros.get("protein_g"),
        macros.get("carb_g"),
        macros.get("fat_g"),
        macros.get("fiber_g"),
        macros.get("sugar_g"),
        macros.get("sodium_mg"),
        as_float(record.get("sat_fat_g") if "sat_fat_g" in record else macros.get("sat_fat_g")),
        as_float(
            record.get("trans_fat_g") if "trans_fat_g" in record else macros.get("trans_fat_g")
        ),
        as_float(
            record.get("cholesterol_mg")
            if "cholesterol_mg" in record
            else macros.get("cholesterol_mg")
        ),
        micros_json,
        allergens_json,
        record.get("source_url") or "",
        record.get("license") or "",
        as_float(record.get("confidence")),
        as_float(record.get("baseline_oil_g_per_100g")) or 0.0,
        record.get("oil_basis") or "unknown",
        built_at,
    )


def insert_foods(conn: sqlite3.Connection, records: list[dict[str, Any]], built_at: str) -> None:
    sql = """
    INSERT INTO foods (
      id, source, source_id, name, brand, aliases_text, category, description,
      serving_size_g, density_g_ml, edible_portion, state, preparation,
      energy_kcal_100g, protein_g_100g, carb_g_100g, fat_g_100g,
      fiber_g_100g, sugar_g_100g, sodium_mg_100g,
      sat_fat_g_100g, trans_fat_g_100g, cholesterol_mg_100g,
      micros_json, allergens_json, source_url, license, confidence,
      baseline_oil_g_per_100g, oil_basis, updated_at
    ) VALUES (
      ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
      ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
    )
    """
    conn.executemany(sql, [food_row(record, built_at) for record in records])


def insert_aliases(conn: sqlite3.Connection, records: list[dict[str, Any]]) -> None:
    rows: list[tuple[str, str, str, str, str]] = []
    for record in records:
        for alias in clean_aliases(record):
            rows.append((record["id"], alias, "en", "Latn", record["source"]))
    conn.executemany(
        "INSERT INTO food_aliases (food_id, alias, lang, script, source) VALUES (?, ?, ?, ?, ?)",
        rows,
    )


def insert_portions(conn: sqlite3.Connection, records: list[dict[str, Any]]) -> None:
    rows: list[tuple[str, str, str, float | None, float | None, str | None, str]] = []
    for record in records:
        kind = record["kind"]
        portions = record.get("portions") or []
        if isinstance(portions, list) and portions:
            for index, portion in enumerate(portions, start=1):
                if not isinstance(portion, dict):
                    continue
                unit = str(portion.get("unit") or "serving").strip()
                grams = as_float(portion.get("grams"))
                ml = as_float(portion.get("ml"))
                density = as_float(record.get("density_g_ml"))
                if grams is None and ml is not None and density:
                    grams = ml * density
                if ml is None and grams is not None and density:
                    ml = grams / density
                rows.append(
                    (
                        f"portion:{record['id']}:{index}:{slugify(unit)}",
                        record["id"],
                        unit,
                        grams,
                        ml,
                        portion.get("description") or None,
                        portion.get("source") or record["source"],
                    )
                )
        else:
            serving = as_float(
                record.get("serving_grams") if kind == "recipe" else record.get("serving_size_g")
            )
            if serving:
                rows.append(
                    (
                        f"portion:{record['id']}:1:serving",
                        record["id"],
                        "serving",
                        serving,
                        None,
                        "Default serving derived from serving weight",
                        record["source"],
                    )
                )
    conn.executemany(
        """
        INSERT INTO food_portions (id, food_id, unit, grams, ml, description, source)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def insert_recipes(
    conn: sqlite3.Connection,
    records: list[dict[str, Any]],
    energy_checks: list[dict[str, Any]],
) -> None:
    recipe_records = [record for record in records if record["kind"] == "recipe"]
    checks = {check["id"]: check for check in energy_checks}
    rows: list[tuple[Any, ...]] = []
    for record in recipe_records:
        macros = record["per_100g"]
        serving = as_float(record.get("serving_grams"))
        energy = macros.get("energy_kcal")
        per_serving = round(energy * serving / 100.0, 1) if energy is not None and serving else None
        qa = {
            "gravy": record.get("gravy"),
            "confidence": as_float(record.get("confidence")),
            "note": record.get("note"),
            "allergens": record.get("allergens") or [],
            "density_g_ml": as_float(record.get("density_g_ml")),
            "sugar_g_100g": macros.get("sugar_g"),
            "sat_fat_g_100g": as_float(macros.get("sat_fat_g")),
            "trans_fat_g_100g": as_float(macros.get("trans_fat_g")),
            "cholesterol_mg_100g": as_float(macros.get("cholesterol_mg")),
            "per_serving_kcal": per_serving,
            "energy_check": checks.get(record["id"]),
            "approximate": True,
        }
        rows.append(
            (
                record["id"],
                record["source"],
                str(record["source_id"]) if record.get("source_id") not in (None, "") else None,
                record["name"].strip(),
                json.dumps(clean_aliases(record), ensure_ascii=False),
                record.get("cuisine") or None,
                record.get("region") or None,
                record.get("serving_unit") or None,
                serving,
                energy,
                macros.get("protein_g"),
                macros.get("carb_g"),
                macros.get("fat_g"),
                macros.get("fiber_g"),
                macros.get("sodium_mg"),
                as_float(record.get("baseline_oil_g_per_100g")),
                record["oil_basis"],
                json.dumps(record.get("ingredients") or [], ensure_ascii=False),
                record.get("source_url") or "",
                record.get("license") or "",
                json.dumps(qa, ensure_ascii=False),
            )
        )
    conn.executemany(
        """
        INSERT INTO recipes (
          id, source, source_id, name, aliases_json, cuisine, region, serving_unit,
          serving_grams, energy_kcal_100g, protein_g_100g, carb_g_100g, fat_g_100g,
          fiber_g_100g, sodium_mg_100g, baseline_oil_g_per_100g, oil_basis,
          ingredients_json, source_url, license, qa_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )


def fts_search(conn: sqlite3.Connection, query: str, limit: int = 5) -> list[sqlite3.Row]:
    sql = """
    SELECT f.id, f.name, f.source, f.category, f.energy_kcal_100g,
           bm25(foods_fts) AS rank
    FROM foods_fts
    JOIN foods f ON f.rowid = foods_fts.rowid
    WHERE foods_fts MATCH ?
    ORDER BY rank, f.name
    LIMIT ?
    """
    # Keep the demo queries to plain tokens; real API code must parameterize too.
    return list(conn.execute(sql, (query, limit)))


def build_database(
    out_path: Path,
    records: list[dict[str, Any]],
    datasets: list[dict[str, Any]],
    inputs: list[dict[str, Any]],
    energy_checks: list[dict[str, Any]],
    warnings: list[Issue],
    tolerance: float,
    vacuum: bool,
) -> dict[str, Any]:
    out_path = out_path.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    built_at = utc_now()
    combined_hash = hashlib.sha256()
    for item in inputs:
        combined_hash.update(f"{item['path']}:{item['sha256']}\n".encode())

    fd, temp_name = tempfile.mkstemp(prefix=f"{out_path.name}.tmp.", dir=str(out_path.parent))
    os.close(fd)
    temp_path = Path(temp_name)
    temp_path.unlink()

    counts: dict[str, int] = {}
    smoke: dict[str, list[dict[str, Any]]] = {}
    checks: dict[str, str] = {}
    try:
        conn = sqlite3.connect(temp_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA page_size=4096")
        conn.executescript(SCHEMA)
        try:
            with conn:
                insert_foods(conn, records, built_at)
                insert_aliases(conn, records)
                insert_portions(conn, records)
                insert_recipes(conn, records, energy_checks)
                conn.executescript(EXTRA_INDEXES)

            # Rebuild from the content table, then verify the external-content index.
            conn.execute("INSERT INTO foods_fts(foods_fts) VALUES('rebuild')")
            conn.execute("INSERT INTO foods_fts(foods_fts) VALUES('integrity-check')")
            checks["fts_integrity"] = "ok"

            for query in ("dal", "roti", "rice"):
                smoke[query] = [
                    {
                        "id": row["id"],
                        "name": row["name"],
                        "category": row["category"],
                        "energy_kcal_100g": row["energy_kcal_100g"],
                        "rank": round(float(row["rank"]), 4),
                    }
                    for row in fts_search(conn, query)
                ]

            fk_rows = list(conn.execute("PRAGMA foreign_key_check"))
            checks["foreign_key_check"] = "ok" if not fk_rows else f"{len(fk_rows)} violation(s)"
            quick = conn.execute("PRAGMA quick_check").fetchone()
            checks["quick_check"] = str(quick[0]) if quick else "unknown"

            counts = {
                "foods": conn.execute("SELECT COUNT(*) FROM foods").fetchone()[0],
                "foods_kind_food": conn.execute(
                    "SELECT COUNT(*) FROM foods f WHERE NOT EXISTS "
                    "(SELECT 1 FROM recipes r WHERE r.id = f.id)"
                ).fetchone()[0],
                "foods_recipe_mirrors": conn.execute(
                    "SELECT COUNT(*) FROM foods f JOIN recipes r ON r.id = f.id"
                ).fetchone()[0],
                "recipes": conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0],
                "food_aliases": conn.execute("SELECT COUNT(*) FROM food_aliases").fetchone()[0],
                "food_portions": conn.execute("SELECT COUNT(*) FROM food_portions").fetchone()[0],
                "recipe_oil_included": conn.execute(
                    "SELECT COUNT(*) FROM recipes WHERE oil_basis = 'included'"
                ).fetchone()[0],
                "recipe_oil_none": conn.execute(
                    "SELECT COUNT(*) FROM recipes WHERE oil_basis = 'none'"
                ).fetchone()[0],
                "recipe_oil_unknown": conn.execute(
                    "SELECT COUNT(*) FROM recipes WHERE oil_basis = 'unknown'"
                ).fetchone()[0],
                "recipes_with_oil_baseline": conn.execute(
                    "SELECT COUNT(*) FROM recipes WHERE baseline_oil_g_per_100g IS NOT NULL"
                ).fetchone()[0],
            }
            if checks["foreign_key_check"] != "ok" or checks["quick_check"] != "ok":
                raise RuntimeError(f"database check failed: {checks}")
            if counts["foods"] != len(records):
                raise RuntimeError("foods row count does not match input record count")
            if counts["recipes"] != sum(1 for r in records if r["kind"] == "recipe"):
                raise RuntimeError("recipes row count does not match input recipes")

            qa = {
                "tolerance_pct": tolerance,
                "energy_checks": energy_checks,
                "warnings": [warning.as_dict() for warning in warnings],
                "errors": [],
                "checks": checks,
                "fts_smoke": smoke,
                "settings": {
                    "journal_mode": "delete",
                    "vacuum": vacuum,
                    "mirrored_recipes_in_foods": True,
                    "private_inputs_allowed": False,
                    "sha256_scope": "combined input files",
                },
            }
            sources = sorted({str(record["source"]) for record in records})
            versions = []
            notes = []
            for dataset in datasets:
                versions.append(f"{dataset['name']}@{dataset['version']}")
                if dataset.get("description"):
                    notes.append(str(dataset["description"]))
                if dataset.get("disclaimer"):
                    notes.append(str(dataset["disclaimer"]))
            manifest = (
                ", ".join(sources),
                "; ".join(versions) or "unversioned",
                built_at,
                combined_hash.hexdigest(),
                json.dumps(inputs, ensure_ascii=False),
                json.dumps(counts, ensure_ascii=False),
                json.dumps(qa, ensure_ascii=False),
                "\n\n".join(notes) or None,
            )
            with conn:
                conn.execute(
                    """
                    INSERT INTO manifest
                    (id, source, version, built_at, sha256, inputs_json, counts_json,
                     qa_json, notes)
                    VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    manifest,
                )
            conn.execute("PRAGMA application_id = 0x47524C4E")  # 'GRLN'
            conn.execute("PRAGMA user_version = 1")
            conn.execute("PRAGMA optimize")
            if vacuum:
                conn.execute("VACUUM")
            conn.commit()
        finally:
            conn.close()

        os.replace(temp_path, out_path)
        os.chmod(out_path, 0o644)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise

    output_hash = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return {
        "path": display_path(out_path),
        "bytes": out_path.stat().st_size,
        "sha256": output_hash,
        "built_at": built_at,
        "counts": counts,
        "checks": checks,
        "fts_smoke": smoke,
    }


def print_summary(
    records: list[dict[str, Any]],
    datasets: list[dict[str, Any]],
    warnings: list[Issue],
    energy_checks: list[dict[str, Any]],
    result: dict[str, Any],
    tolerance: float,
) -> None:
    print("GramLens nutrition DB build")
    for dataset in datasets:
        print(
            f"  input: {dataset['path']}  "
            f"({dataset['name']}@{dataset['version']}, {dataset['bytes']} bytes, "
            f"sha256 {dataset['sha256'][:12]}...)"
        )
    print(
        f"  records: {len(records)} "
        f"({sum(1 for r in records if r['kind'] == 'food')} foods, "
        f"{sum(1 for r in records if r['kind'] == 'recipe')} recipes)"
    )
    print(f"  QA: 0 errors, {len(warnings)} warning(s)")
    print()

    print(f"Energy identity 4P+4C+9F (tolerance {tolerance:g}%):")
    for check in energy_checks:
        if check["status"] == "missing":
            print(f"  SKIP  {check['id']:36s} missing required macro(s)")
            continue
        dev = (check["atwater_kcal"] - check["energy_kcal"]) / max(check["energy_kcal"], 1.0) * 100
        print(
            f"  {check['status'].upper():5s} {check['id']:36s} "
            f"kcal={check['energy_kcal']:6.1f} 4P4C9F={check['atwater_kcal']:6.1f} "
            f"dev={dev:+5.1f}%"
        )
    print()

    if warnings:
        print(f"Warnings ({len(warnings)}):")
        for warning in warnings[:20]:
            print(f"  {warning.format()}")
        if len(warnings) > 20:
            print(f"  ... {len(warnings) - 20} more (stored in the manifest)")
        print()
    else:
        print("Warnings: none")
        print()

    print("FTS smoke queries:")
    for query, rows in result["fts_smoke"].items():
        rendered = ", ".join(f"{row['name']} ({row['id']})" for row in rows[:4]) or "<none>"
        print(f"  {query:5s} -> {rendered}")
    print()

    counts = result["counts"]
    print(
        "Counts: "
        f"foods={counts['foods']} "
        f"({counts['foods_kind_food']} foods + {counts['foods_recipe_mirrors']} recipe mirrors), "
        f"recipes={counts['recipes']}, aliases={counts['food_aliases']}, "
        f"portions={counts['food_portions']}"
    )
    print(
        "Recipe oil: "
        f"included={counts['recipe_oil_included']} none={counts['recipe_oil_none']} "
        f"unknown={counts['recipe_oil_unknown']} "
        f"(baseline present={counts['recipes_with_oil_baseline']}/{counts['recipes']})"
    )
    print(
        f"DB checks: fts_integrity={result['checks']['fts_integrity']} "
        f"foreign_keys={result['checks']['foreign_key_check']} "
        f"quick_check={result['checks']['quick_check']}"
    )
    print(
        f"Wrote {result['path']} ({result['bytes']} bytes, "
        f"sha256 {result['sha256'][:16]}...) at {result['built_at']}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--input",
        action="append",
        type=Path,
        help="JSON dataset (repeatable). Defaults to the public seed datasets",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Output SQLite path")
    parser.add_argument(
        "--energy-tolerance",
        type=float,
        default=20.0,
        help="Maximum allowed |kcal - (4P+4C+9F)| as %% of kcal (default 20)",
    )
    parser.add_argument(
        "--json-report", type=Path, help="Optional path for a machine-readable build report"
    )
    parser.add_argument(
        "--no-vacuum", action="store_true", help="Skip VACUUM (faster local iterations)"
    )
    args = parser.parse_args(argv)

    if args.energy_tolerance <= 0 or args.energy_tolerance > 100:
        parser.error("--energy-tolerance must be between 0 and 100")
    inputs = args.input or [path for path in DEFAULT_INPUTS if path.exists()]
    try:
        records, datasets, input_meta = load_inputs(list(inputs))
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 2

    errors, warnings, energy_checks = validate(records, args.energy_tolerance)
    if errors:
        print(f"QA FAILED: {len(errors)} error(s), {len(warnings)} warning(s)", file=sys.stderr)
        for issue in errors:
            print(f"  {issue.format()}", file=sys.stderr)
        for warning in warnings:
            print(f"  {warning.format()}", file=sys.stderr)
        print("No database written. Fix the inputs and rebuild.", file=sys.stderr)
        return 1

    try:
        result = build_database(
            args.out,
            records,
            datasets,
            input_meta,
            energy_checks,
            warnings,
            args.energy_tolerance,
            vacuum=not args.no_vacuum,
        )
    except (sqlite3.Error, RuntimeError, OSError) as exc:
        print(f"BUILD FAILED: {exc}", file=sys.stderr)
        return 1

    print_summary(records, datasets, warnings, energy_checks, result, args.energy_tolerance)

    if args.json_report:
        report = {
            "built_at": result["built_at"],
            "output": {
                "path": result["path"],
                "bytes": result["bytes"],
                "sha256": result["sha256"],
            },
            "inputs": input_meta,
            "datasets": datasets,
            "counts": result["counts"],
            "checks": result["checks"],
            "fts_smoke": result["fts_smoke"],
            "tolerance_pct": args.energy_tolerance,
            "energy_checks": energy_checks,
            "warnings": [warning.as_dict() for warning in warnings],
        }
        args.json_report.parent.mkdir(parents=True, exist_ok=True)
        args.json_report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Report: {display_path(args.json_report)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
