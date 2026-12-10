"""Read-only access to the separate nutrition database."""

from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path
from typing import Any

from app.db.database import connect_readonly
from app.utils import json_loads, normalize_name

logger = logging.getLogger("gramlens.nutrition")

_TOKEN = re.compile(r"[a-z0-9]+")
_SOURCE_LABELS = {
    "gramlens_curated": "GramLens curated",
    "usda": "USDA FoodData Central",
    "personal": "Personal",
    "user": "Your food",
    "label": "Nutrition label",
    "demo": "Demo fixture",
    "none": "Unresolved",
    "off": "Open Food Facts",
    "indb": "INDB (private)",
}

DEFAULT_DENSITIES: dict[str, float] = {
    "rice": 0.90,
    "dal": 1.10,
    "sabzi": 0.90,
    "curry": 1.00,
    "paneer": 1.02,
    "curd": 1.03,
    "yogurt": 1.03,
    "raita": 1.02,
    "oil": 0.92,
    "ghee": 0.90,
    "milk": 1.03,
    "soup": 1.00,
    "poha": 0.80,
    "upma": 0.85,
    "biryani": 0.95,
}
CATEGORY_DENSITY = 0.90


def source_label(source: str | None) -> str:
    return _SOURCE_LABELS.get(source or "none", source or "Unresolved")


def _tokens(query: str) -> list[str]:
    return [tok for tok in _TOKEN.findall(normalize_name(query)) if len(tok) >= 2][:8]


def _phrase(query: str) -> str:
    """Lowercase/punctuation-normalized phrase without dropping stop words."""

    return re.sub(r"[^a-z0-9]+", " ", (query or "").casefold()).strip()


def _fts_query(query: str) -> str:
    tokens = _tokens(query)
    return " OR ".join(f'"{tok}"*' for tok in tokens)


def _macros(energy: Any, protein: Any, carb: Any, fat: Any, fiber: Any, sugar: Any,
            sodium: Any, sat_fat: Any, trans_fat: Any) -> dict[str, float]:
    def num(value: Any) -> float:
        try:
            return float(value) if value is not None else 0.0
        except (TypeError, ValueError):
            return 0.0

    return {
        "energy_kcal": num(energy),
        "protein_g": num(protein),
        "carb_g": num(carb),
        "fat_g": num(fat),
        "fiber_g": num(fiber),
        "sugar_g": num(sugar),
        "sodium_mg": num(sodium),
        "sat_fat_g": num(sat_fat),
        "trans_fat_g": num(trans_fat),
    }


def food_per_100g(row: sqlite3.Row | dict[str, Any]) -> dict[str, float]:
    return _macros(
        row["energy_kcal_100g"],
        row["protein_g_100g"],
        row["carb_g_100g"],
        row["fat_g_100g"],
        row["fiber_g_100g"],
        row["sugar_g_100g"],
        row["sodium_mg_100g"],
        row_value(row, "sat_fat_g_100g"),
        row_value(row, "trans_fat_g_100g"),
    )


def recipe_per_100g(row: sqlite3.Row | dict[str, Any]) -> dict[str, float]:
    qa = json_loads(row_value(row, "qa_json"), {}) or {}
    return _macros(
        row["energy_kcal_100g"],
        row["protein_g_100g"],
        row["carb_g_100g"],
        row["fat_g_100g"],
        row["fiber_g_100g"],
        qa.get("sugar_g_100g"),
        row["sodium_mg_100g"],
        qa.get("sat_fat_g_100g"),
        qa.get("trans_fat_g_100g"),
    )


def _source_priority(candidate: dict[str, Any]) -> int:
    return {
        "personal": 4,
        "gramlens_curated": 3,
        "usda": 2,
        "demo": 1,
    }.get(str(candidate.get("source") or ""), 0)


def _extra_tokens(query: str, candidate: dict[str, Any]) -> int:
    q = set(_tokens(query))
    c = set(_tokens(str(candidate.get("name") or "")))
    return len(c - q)


def _relevance(query: str, candidate: dict[str, Any]) -> float:
    """Cheap deterministic ranking for merged recipe/food search results."""
    q = _phrase(query)
    if not q:
        return 0.5
    name = _phrase(str(candidate.get("name") or ""))
    aliases = [_phrase(str(a)) for a in candidate.get("aliases") or []]
    if q == name:
        return 1.0
    if q in aliases:
        return 0.97
    if name.startswith(q) or q.startswith(name):
        return 0.94
    tokens = set(_tokens(query))
    name_tokens = set(name.split())
    alias_tokens = {tok for alias in aliases for tok in alias.split()}
    if tokens and tokens <= name_tokens:
        return 0.90
    if tokens and tokens <= alias_tokens:
        return 0.86
    overlap = len(tokens & (name_tokens | alias_tokens)) / max(1, len(tokens))
    return 0.5 + 0.35 * overlap


def row_value(row: sqlite3.Row | dict[str, Any], key: str, default: Any = None) -> Any:
    try:
        if isinstance(row, sqlite3.Row):
            return row[key]
        return row.get(key, default)
    except (IndexError, KeyError):
        return default


class NutritionDB:
    """Thin read-only wrapper that degrades to empty results when absent."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    @property
    def available(self) -> bool:
        return self.path.exists()

    def _connect(self) -> sqlite3.Connection | None:
        if not self.available:
            return None
        try:
            return connect_readonly(self.path)
        except (FileNotFoundError, sqlite3.Error) as exc:
            logger.warning("nutrition db unavailable: %s", exc)
            return None

    def status(self) -> dict[str, Any]:
        if not self.available:
            return {
                "available": False,
                "path": str(self.path),
                "error": "nutrition database not built (run `make data`)",
                "db_version": None,
                "foods": 0,
                "recipes": 0,
            }
        conn = self._connect()
        if conn is None:
            return {
                "available": False,
                "path": str(self.path),
                "error": "nutrition database is not readable",
                "db_version": None,
                "foods": 0,
                "recipes": 0,
            }
        try:
            foods = conn.execute("SELECT COUNT(*) AS n FROM foods").fetchone()["n"]
            recipes = conn.execute("SELECT COUNT(*) AS n FROM recipes").fetchone()["n"]
            return {
                "available": True,
                "path": str(self.path),
                "error": None,
                "db_version": self._db_version(conn),
                "foods": int(foods),
                "recipes": int(recipes),
            }
        except sqlite3.Error as exc:
            return {
                "available": False,
                "path": str(self.path),
                "error": f"nutrition database schema error: {exc}",
                "db_version": None,
                "foods": 0,
                "recipes": 0,
            }
        finally:
            conn.close()

    @staticmethod
    def _db_version(conn: sqlite3.Connection) -> str | None:
        try:
            row = conn.execute(
                "SELECT value FROM manifest WHERE key IN ('version', 'db_version') LIMIT 1"
            ).fetchone()
            if row:
                return str(row["value"])
        except sqlite3.Error:
            pass
        try:
            row = conn.execute("SELECT * FROM manifest LIMIT 1").fetchone()
            if row is not None:
                data = dict(row)
                for key in ("version", "db_version", "value"):
                    if key in data and data[key]:
                        return str(data[key])
        except sqlite3.Error:
            pass
        return None

    def db_version(self) -> str | None:
        conn = self._connect()
        if conn is None:
            return None
        try:
            return self._db_version(conn)
        finally:
            conn.close()

    def search_foods(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Retrieve a candidate pool for the matcher.

        Exact name/alias hits and prefix hits come first, then FTS5 BM25
        results.  The caller re-scores these candidates with the semantic
        matcher, so recall matters more than this method's own ordering.
        """

        conn = self._connect()
        if conn is None:
            return []
        try:
            phrase = _phrase(query)
            wanted = max(limit, 1)
            pool_limit = max(wanted * 4, 120)
            rows: list[sqlite3.Row] = []
            seen: set[str] = set()

            def add(found: list[sqlite3.Row]) -> None:
                for row in found:
                    food_id = str(row["id"])
                    if food_id in seen:
                        continue
                    seen.add(food_id)
                    rows.append(row)

            if phrase:
                add(
                    conn.execute(
                        "SELECT f.* FROM foods f WHERE LOWER(f.name) = ? LIMIT ?",
                        (phrase, pool_limit),
                    ).fetchall()
                )
                add(
                    conn.execute(
                        "SELECT f.* FROM food_aliases a JOIN foods f ON f.id = a.food_id "
                        "WHERE a.alias = ? COLLATE NOCASE "
                        "ORDER BY CASE f.source WHEN 'gramlens_curated' THEN 0 "
                        "WHEN 'usda' THEN 1 ELSE 2 END, "
                        "f.confidence DESC, LENGTH(f.name), f.name LIMIT ?",
                        (phrase, pool_limit),
                    ).fetchall()
                )
                add(
                    conn.execute(
                        "SELECT f.* FROM foods f WHERE LOWER(f.name) LIKE ? "
                        "ORDER BY LENGTH(f.name) LIMIT ?",
                        (f"{phrase}%", pool_limit),
                    ).fetchall()
                )

            fts_query = _fts_query(query)
            if fts_query:
                try:
                    add(
                        conn.execute(
                            "SELECT f.* FROM foods_fts "
                            "JOIN foods f ON f.rowid = foods_fts.rowid "
                            "WHERE foods_fts MATCH ? ORDER BY bm25(foods_fts) LIMIT ?",
                            (fts_query, pool_limit),
                        ).fetchall()
                    )
                except sqlite3.Error:
                    pass
            if not rows:
                tokens = _tokens(query)
                if tokens:
                    clauses = " OR ".join("LOWER(f.name) LIKE ?" for _ in tokens)
                    params = [f"%{tok}%" for tok in tokens]
                    add(
                        conn.execute(
                            f"SELECT f.* FROM foods f WHERE {clauses} "
                            "ORDER BY f.confidence DESC LIMIT ?",
                            [*params, pool_limit],
                        ).fetchall()
                    )
            return [self._food_candidate(dict(row)) for row in rows[:pool_limit]]
        except sqlite3.Error as exc:
            logger.warning("nutrition food search failed: %s", exc)
            return []
        finally:
            conn.close()

    def recipe_candidates(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        conn = self._connect()
        if conn is None:
            return []
        try:
            tokens = _tokens(query)
            if tokens:
                clauses = (
                    "LOWER(name) LIKE ? OR LOWER(COALESCE(aliases_json, '')) LIKE ?"
                )
                conditions = " OR ".join(f"({clauses})" for _ in tokens)
                params: list[Any] = []
                for tok in tokens:
                    params.extend([f"%{tok}%", f"%{tok}%"])
                rows = conn.execute(
                    f"SELECT * FROM recipes WHERE {conditions} LIMIT 80", params
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM recipes LIMIT 80").fetchall()
            candidates = [self._recipe_candidate(dict(row)) for row in rows]
            candidates.sort(key=lambda item: item["name"].lower())
            return candidates[:limit]
        except sqlite3.Error as exc:
            logger.warning("nutrition recipe search failed: %s", exc)
            return []
        finally:
            conn.close()

    def get_food(self, food_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        if conn is None:
            return None
        try:
            row = conn.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
            return self._food_candidate(dict(row)) if row else None
        finally:
            conn.close()

    def get_recipe(self, recipe_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        if conn is None:
            return None
        try:
            row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
            return self._recipe_candidate(dict(row)) if row else None
        finally:
            conn.close()

    def search_all(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()
        for candidate in [
            *self.recipe_candidates(query, limit=limit),
            *self.search_foods(query, limit=limit),
        ]:
            if candidate["id"] in seen:
                continue
            seen.add(candidate["id"])
            merged.append(candidate)
        merged.sort(
            key=lambda item: (
                -_relevance(query, item),
                -_source_priority(item),
                -float(item.get("confidence") or 0.0),
                _extra_tokens(query, item),
                len(str(item.get("name") or "")),
                str(item.get("name") or "").casefold(),
            )
        )
        return merged[:limit]

    def density_for(self, name: str) -> tuple[float, bool, str]:
        """Return (density g/ml, estimated?, basis)."""

        normalized = normalize_name(name)
        conn = self._connect()
        if conn is not None:
            try:
                rows = conn.execute(
                    "SELECT name, density_g_ml FROM foods "
                    "WHERE density_g_ml IS NOT NULL "
                    "AND (LOWER(name) = ? OR LOWER(name) LIKE ?) "
                    "ORDER BY CASE WHEN LOWER(name) = ? THEN 0 ELSE 1 END, "
                    "LENGTH(name) LIMIT 5",
                    (normalized, f"%{normalized}%", normalized),
                ).fetchall()
                for row in rows:
                    if row["density_g_ml"]:
                        return float(row["density_g_ml"]), False, f"measured: {row['name']}"
            except sqlite3.Error:
                pass
            finally:
                conn.close()
        for tok in normalized.split():
            if tok in DEFAULT_DENSITIES:
                return DEFAULT_DENSITIES[tok], True, f"{tok} category"
        return CATEGORY_DENSITY, True, "generic category"

    @staticmethod
    def _food_candidate(row: dict[str, Any]) -> dict[str, Any]:
        aliases = row_value(row, "aliases_text") or ""
        # New databases use " | " because commas are part of USDA names.
        # Keep the comma fallback for older test fixtures/local databases.
        separator = "|" if "|" in aliases else ","
        return {
            "id": row["id"],
            "kind": "food",
            "name": row["name"],
            "brand": row_value(row, "brand"),
            "source": row_value(row, "source") or "unknown",
            "source_id": row_value(row, "source_id"),
            "source_label": source_label(row_value(row, "source")),
            "per_100g": food_per_100g(row),
            "serving_grams": row_value(row, "serving_size_g"),
            "density_g_ml": row_value(row, "density_g_ml"),
            "baseline_oil_g_per_100g": row_value(row, "baseline_oil_g_per_100g"),
            "oil_basis": row_value(row, "oil_basis") or "unknown",
            "confidence": row_value(row, "confidence"),
            "state": row_value(row, "state"),
            "preparation": row_value(row, "preparation"),
            "category": row_value(row, "category"),
            "aliases": [part.strip() for part in aliases.split(separator) if part.strip()],
        }

    @staticmethod
    def _recipe_candidate(row: dict[str, Any]) -> dict[str, Any]:
        qa = json_loads(row_value(row, "qa_json"), {}) or {}
        return {
            "id": row["id"],
            "kind": "recipe",
            "name": row["name"],
            "brand": None,
            "source": row["source"],
            "source_id": row_value(row, "source_id"),
            "source_label": source_label(row["source"]),
            "per_100g": recipe_per_100g(row),
            "serving_grams": row_value(row, "serving_grams"),
            "density_g_ml": qa.get("density_g_ml"),
            "baseline_oil_g_per_100g": row_value(row, "baseline_oil_g_per_100g"),
            "oil_basis": row_value(row, "oil_basis") or "included",
            "confidence": 0.85,
            "state": "cooked",
            "preparation": None,
            "category": row_value(row, "cuisine"),
            "aliases": json_loads(row_value(row, "aliases_json"), []) or [],
        }


