"""Stage 2 — local-only grounding: personal → recipe → food → unresolved."""

from __future__ import annotations

import re
import sqlite3
from difflib import SequenceMatcher
from typing import Any

from app.config import Settings
from app.db import repo
from app.db.nutrition import NutritionDB, source_label
from app.stages.stage3_math import grams_ratio_flag
from app.utils import clamp, name_tokens, new_id, normalize_name, utc_now_iso

ACCEPT_SCORE = 0.82
LOW_SCORE = 0.65
# Below LOW_SCORE we still choose the closest record rather than silently
# zeroing a real food.  The item is flagged "confirm_match"/"approximate_match"
# and the review screen can show it as a best guess.  Only a match below this
# floor, with no category fallback, stays unresolved.
MIN_CHOOSE_SCORE = 0.30

# VLMs often append a short explanation: "dal (lentil curry)", "roti
# (whole-wheat flatbread)". The base name is the part a cook would recognise;
# keeping the whole phrase as well means a genuinely distinguishing
# parenthetical can still win.
_DESCRIPTOR = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_DESCRIPTOR_CONTENT = re.compile(r"\(([^)]*)\)|\[([^\]]*)\]")


def _strip_descriptors(name: str) -> str:
    return _DESCRIPTOR.sub(" ", name or "")


def _descriptor_contents(name: str) -> list[str]:
    return [left or right for left, right in _DESCRIPTOR_CONTENT.findall(name or "")]


def _singular(token: str) -> str:
    """Small English plural fold for food names ("tomatoes" → "tomato")."""

    if len(token) > 3:
        if token.endswith("ies"):
            return token[:-3] + "y"
        if token.endswith(("oes", "ches", "shes", "ses", "xes", "zes")):
            return token[:-2]
        if token.endswith("s") and not token.endswith(("ss", "us", "is")):
            return token[:-1]
    return token


# A tiny Indian/English food ontology.  This is deliberately not a generic
# thesaurus: only swaps that keep the food identity (or are the closest safe
# fallback) belong here.  A wrong synonym is worse than an unresolved item.
_SYNONYMS: dict[str, tuple[str, ...]] = {
    "aloo": ("potato",),
    "anda": ("egg",),
    "aubergine": ("eggplant",),
    "baingan": ("eggplant",),
    "beetroot": ("beet",),
    "bhindi": ("okra",),
    "brinjal": ("eggplant",),
    "capsicum": ("pepper",),
    "chana": ("chickpea",),
    "chappatti": ("chapati",),
    "chapatti": ("chapati",),
    "cheeni": ("sugar",),
    "chole": ("chickpea",),
    "coke": ("soft", "drink"),
    "cola": ("soft", "drink"),
    "courgette": ("zucchini",),
    "curd": ("yogurt",),
    "dahi": ("yogurt",),
    "doodh": ("milk",),
    "garbanzo": ("chickpea",),
    "ghee": ("clarified", "butter"),
    "gobi": ("cauliflower",),
    "groundnut": ("peanut",),
    "gur": ("jaggery",),
    "kela": ("banana",),
    "maize": ("corn",),
    "matar": ("peas",),
    "moongphali": ("peanut",),
    "omelet": ("omelette",),
    "paneer": ("paneer",),
    "prawn": ("shrimp",),
    "prawns": ("shrimp",),
    "pyaaz": ("onion",),
    "pyaz": ("onion",),
    "sarson": ("mustard",),
    "shahad": ("honey",),
    "shimla": ("pepper",),
    "soda": ("soft", "drink"),
    "tamatar": ("tomato",),
    "tel": ("oil",),
    "wholewheat": ("whole", "wheat"),
    "yoghurt": ("yogurt",),
    "biscuit": ("cookie",),
    "biscuits": ("cookie",),
    "burger": ("hamburger",),
}

# Extra words that usually mean a more processed/composite record.  They are
# penalised only when they are not in the user's own query, so "frozen yogurt"
# still matches frozen yogurt.
_PROCESSING_WORDS = {
    "applebee",
    "babyfood",
    "bottled",
    "cake",
    "canned",
    "candy",
    "cappuccino",
    "commercially",
    "condensed",
    "cookie",
    "cracker",
    "dehydrated",
    "denny",
    "dessert",
    "domino",
    "dried",
    "dry",
    "evaporated",
    "fast",
    "filling",
    "flavored",
    "flavoured",
    "friday",
    "frozen",
    "iced",
    "imitation",
    "industry",
    "instant",
    "juice",
    "kfc",
    "king",
    "latte",
    "lunch",
    "macchiato",
    "mcdonald",
    "mcdonalds",
    "mixture",
    "mix",
    "mocha",
    "nectar",
    "pie",
    "pizza",
    "powder",
    "powdered",
    "prepared",
    "pudding",
    "ready",
    "refrigerated",
    "restaurant",
    "roll",
    "salad",
    "sandwich",
    "sauce",
    "school",
    "snack",
    "soup",
    "starbucks",
    "stew",
    "strudel",
    "substitute",
    "sweetened",
    "taco",
    "topping",
    "wendy",
    "bun",
}

# Words that change what the food *is*, not how it was cooked.  "Chicken,
# meatless" is a legume product; it must not outrank real chicken merely
# because the VLM guessed a different cooking method.
_SUBSTITUTE_WORDS = {"imitation", "meatless", "mock", "substitute"}


def _concept_tokens(text: str) -> set[str]:
    """Normalize a name into comparable food-concept tokens."""

    tokens = {_singular(token) for token in name_tokens(text)}
    concepts: set[str] = set()
    for token in tokens:
        concepts.update(_SYNONYMS.get(token, (token,)))
    return concepts


def _pair_score(q: set[str], c: set[str]) -> float:
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    intersection = q & c
    sequence = SequenceMatcher(None, " ".join(sorted(q)), " ".join(sorted(c))).ratio()
    if not intersection:
        # A high whole-string ratio catches typos such as "chiken curry".
        return 0.72 * sequence if sequence >= 0.82 else 0.0
    coverage = len(intersection) / len(q)
    reverse = len(intersection) / len(c)
    jaccard = len(intersection) / len(q | c)
    if q <= c:
        # The query is a broader head noun ("bread" vs "bread, whole-wheat").
        # Reward it, but keep very composite names below an exact match.
        return min(0.97, 0.88 + 0.08 * len(q) / len(c))
    if c <= q:
        # The query is more specific than the record ("grilled chicken
        # breast" vs "chicken breast"); still useful, with a lower ceiling.
        return min(0.90, 0.72 + 0.12 * len(c) / len(q))
    return min(
        0.88,
        0.50 * coverage + 0.20 * reverse + 0.20 * sequence + 0.10 * jaccard,
    )


def _variant_score(query: str, candidate: str, *, alias: bool = False) -> float:
    q = _concept_tokens(query)
    c = _concept_tokens(candidate)
    if not q or not c:
        return 0.0
    score = _pair_score(q, c)
    if alias:
        # An exact alias is strong evidence; a fuzzy alias is weaker.  The cap
        # keeps a record's own name ahead of someone else's alias.
        score = 0.97 if score >= 0.999 else min(0.96, score * 0.96)
    return score


def token_score(query: str, candidate_name: str, aliases: list[str] | None = None) -> float:
    queries = [query]
    stripped = _strip_descriptors(query)
    if normalize_name(stripped) and normalize_name(stripped) != normalize_name(query):
        queries.append(stripped)
    for content in _descriptor_contents(query):
        if normalize_name(content) and content not in queries:
            queries.append(content)

    best = 0.0
    for variant_query in queries:
        if not _concept_tokens(variant_query):
            continue
        best = max(best, _variant_score(variant_query, candidate_name))
        for alias in aliases or []:
            best = max(best, _variant_score(variant_query, str(alias), alias=True))
    return best


def _compatibility_penalty(item: dict[str, Any], candidate: dict[str, Any]) -> float:
    penalty = 0.0
    item_state = (item.get("state") or "unknown").lower()
    cand_state = (candidate.get("state") or "unknown").lower()
    # Only raw-vs-ready is a real incompatibility. "fresh"/"liquid"/"packaged"
    # and "cooked" can describe the same ready-to-eat food.  Produce is the
    # exception: a raw apple is still the right record for an apple in a meal.
    if {item_state, cand_state} == {"raw", "cooked"}:
        category = str(candidate.get("category") or "").casefold()
        if category not in {
            "fruit",
            "vegetable",
            "apples",
            "vegetables and vegetable products",
            "fruits and fruit juices",
        }:
            penalty += 0.25
        else:
            # Produce can be eaten raw or cooked, but "cooked beetroot" should
            # still prefer cooked beets over raw beets when both exist.
            penalty += 0.01
    # Preparation is review context, not a lexical penalty.  The VLM's guess
    # is often wrong ("sauteed" for raw fruit), and penalising a known
    # preparation made unknown/processed records outrank real food.
    return penalty


def _source_priority(candidate: dict[str, Any]) -> int:
    return {
        "personal": 4,
        "gramlens_curated": 3,
        "usda": 2,
        "demo": 1,
    }.get(str(candidate.get("source") or ""), 0)


def _processing_penalty(query: str, candidate_name: str) -> float:
    q = _concept_tokens(query)
    c = _concept_tokens(candidate_name)
    extras = c - q
    bad = len(extras & _PROCESSING_WORDS)
    penalty = 0.045 * min(3, bad)
    substitutes = extras & _SUBSTITUTE_WORDS
    penalty += 0.12 * min(2, len(substitutes))
    return penalty


def _item_queries(item: dict[str, Any]) -> list[str]:
    """Canonical plus regional/local names; the VLM often supplies both."""

    names: list[str] = []
    seen: set[str] = set()
    for raw in [item.get("canonical_name"), *(item.get("local_names") or [])]:
        if not isinstance(raw, str) or not raw.strip():
            continue
        key = normalize_name(raw)
        if not key or key in seen:
            continue
        seen.add(key)
        names.append(raw.strip())
    return names[:5]


def _plural_query(value: str) -> str:
    """Cheap plural form for retrieval ("blackberry" → "blackberries")."""

    tokens = normalize_name(value).split()
    if not tokens:
        return value
    last = tokens[-1]
    if last.endswith(("ies", "oes")):
        return value
    if last.endswith("s") and not last.endswith("ss"):
        return value
    if last.endswith("y") and len(last) > 3:
        last = last[:-1] + "ies"
    elif last.endswith(("s", "x", "ch", "sh")) or (
        last.endswith("o") and not last.endswith("oo")
    ):
        last = last + "es"
    else:
        last = last + "s"
    return " ".join([*tokens[:-1], last])


def score_candidate(item: dict[str, Any], candidate: dict[str, Any]) -> float | None:
    """Score a food/recipe candidate; None means incompatible (reject)."""

    brand = (item.get("brand") or "").strip()
    candidate_brand = (candidate.get("brand") or "").strip()
    if brand:
        if not candidate_brand:
            return None
        if normalize_name(brand) != normalize_name(candidate_brand):
            return None
    candidate_name = str(candidate.get("name") or "")
    aliases = [str(alias) for alias in candidate.get("aliases") or []]
    queries = _item_queries(item)
    if not queries:
        return None
    base = 0.0
    best_query = queries[0]
    for query in queries:
        value = token_score(query, candidate_name, aliases)
        if value > base:
            base, best_query = value, query
    if base <= 0:
        return None
    score = base - _compatibility_penalty(item, candidate)
    score -= _processing_penalty(best_query, candidate_name)
    # A long mixed-dish name must not win just because one generated alias is
    # a short fragment ("dark-green leafy") that matches a broad query.
    # Prefer the food itself over a composite that merely contains the words.
    query_concepts = _concept_tokens(best_query)
    candidate_concepts = _concept_tokens(candidate_name)
    extra_concepts = candidate_concepts - query_concepts
    structured = candidate_name.count(",") >= 2 or " and " in candidate_name.casefold()
    if structured and len(extra_concepts) >= 3:
        score -= min(0.30, 0.05 * (len(extra_concepts) - 2))
    elif not structured and len(extra_concepts) >= 6:
        score -= min(0.30, 0.05 * (len(extra_concepts) - 5))
    query_tokens = normalize_name(best_query).split()
    if len(query_tokens) >= 2:
        # The last content word is usually the dish head ("aloo paratha",
        # "chicken biryani").  A candidate that only matches the modifier
        # ("boiled potato" for aloo paratha) is a much weaker answer.
        head = _singular(query_tokens[-1])
        candidate_concepts = _concept_tokens(candidate_name)
        for alias in aliases:
            candidate_concepts |= _concept_tokens(alias)
        if head not in candidate_concepts:
            score -= 0.12
    source = str(candidate.get("source") or "")
    if source == "gramlens_curated":
        score += 0.035
    elif source == "usda":
        score += 0.005
        confidence = candidate.get("confidence")
        if isinstance(confidence, (int, float)):
            score += (float(confidence) - 0.90) * 0.08
    if candidate.get("kind") == "recipe":
        score += 0.02
    if brand and candidate_brand and normalize_name(brand) == normalize_name(candidate_brand):
        score += 0.04
    return round(clamp(score), 4)


def _personal_candidates(
    conn: sqlite3.Connection, user_id: str, item: dict[str, Any]
) -> list[dict[str, Any]]:
    rows = repo.list_personal_foods(conn, user_id, limit=500)
    from app.utils import json_loads

    candidates: list[dict[str, Any]] = []
    for row in rows:
        candidate = {
            "id": row["id"],
            "kind": "food",
            "name": row["display_name"],
            "brand": row.get("brand"),
            "source": "personal",
            "source_id": row["id"],
            "source_label": source_label("personal"),
            "per_100g": json_loads(row.get("per_100g_json"), {}) or {},
            "serving_grams": (json_loads(row.get("portion_json"), {}) or {}).get("serving_grams"),
            "density_g_ml": None,
            "baseline_oil_g_per_100g": (json_loads(row.get("portion_json"), {}) or {}).get(
                "baseline_oil_g_per_100g"
            ),
            "oil_basis": (json_loads(row.get("portion_json"), {}) or {}).get(
                "oil_basis", "unknown"
            ),
            "state": "cooked",
            "preparation": None,
            "aliases": [],
        }
        score = score_candidate(item, candidate)
        if score is not None:
            candidates.append({**candidate, "score": score})
    return candidates


# Category words are used only when lexical matching found no usable record.
# The fallback is always flagged for review; it never silently becomes truth.
_CATEGORY_TERMS: dict[str, set[str]] = {
    "egg": {"egg", "eggs", "omelette", "omelet", "bhurji", "frittata", "quiche"},
    "dairy": {
        "milk",
        "doodh",
        "curd",
        "dahi",
        "yogurt",
        "yoghurt",
        "paneer",
        "cheese",
        "cream",
        "butter",
        "ghee",
    },
    "chicken": {"chicken", "murgh"},
    "meat": {"mutton", "lamb", "goat", "beef", "pork", "bacon", "sausage", "ham"},
    "fish": {"fish", "salmon", "tuna", "cod", "prawn", "prawns", "shrimp", "crab"},
    "bread": {
        "bread",
        "toast",
        "bun",
        "bagel",
        "baguette",
        "naan",
        "roti",
        "chapati",
        "chappatti",
        "paratha",
        "pita",
        "tortilla",
        "wrap",
        "croissant",
        "muffin",
        "sourdough",
        "brioche",
    },
    "rice": {"rice", "biryani", "biriyani", "pilaf", "pulao", "risotto"},
    "pasta": {"pasta", "noodle", "noodles", "spaghetti", "macaroni", "penne", "ramen"},
    "potato": {"potato", "aloo", "fries", "chips"},
    "dal": {
        "dal",
        "daal",
        "lentil",
        "lentils",
        "rajma",
        "chole",
        "chana",
        "chickpea",
        "chickpeas",
        "beans",
    },
    "vegetable": {
        "vegetable",
        "vegetables",
        "sabzi",
        "curry",
        "bhaji",
        "palak",
        "spinach",
        "cauliflower",
        "gobi",
        "okra",
        "bhindi",
        "baingan",
        "brinjal",
        "eggplant",
        "aubergine",
        "lauki",
        "karela",
        "beans",
        "peas",
    },
    "fruit": {
        "apple",
        "banana",
        "mango",
        "orange",
        "grapes",
        "berries",
        "fruit",
        "watermelon",
        "melon",
        "pineapple",
        "pear",
    },
    "sweet": {
        "sugar",
        "honey",
        "jaggery",
        "chocolate",
        "cake",
        "cookie",
        "biscuit",
        "dessert",
        "sweet",
        "halwa",
        "barfi",
        "kheer",
    },
    "beverage": {
        "tea",
        "coffee",
        "juice",
        "soda",
        "cola",
        "coke",
        "drink",
        "water",
        "lassi",
        "shake",
    },
    "oil": {"oil", "ghee", "butter"},
    "snack": {"samosa", "pakora", "momo", "momos", "chips", "namkeen", "bhujia", "cutlet"},
}
_CATEGORY_PRIORITY = [
    "egg",
    "chicken",
    "meat",
    "fish",
    "dairy",
    "bread",
    "rice",
    "pasta",
    "potato",
    "dal",
    "snack",
    "vegetable",
    "fruit",
    "sweet",
    "beverage",
    "oil",
]
_CATEGORY_QUERY = {
    "egg": "egg",
    "dairy": "milk",
    "chicken": "chicken breast",
    "meat": "beef",
    "fish": "fish",
    "bread": "bread",
    "rice": "cooked rice",
    "pasta": "cooked pasta",
    "potato": "boiled potato",
    "dal": "dal",
    "vegetable": "mixed vegetable",
    "fruit": "apple",
    "sweet": "sugar",
    "beverage": "tea",
    "oil": "cooking oil",
    "snack": "samosa",
}
_TERM_QUERY = {
    "paneer": "paneer",
    "cheese": "cheddar cheese",
    "curd": "curd",
    "dahi": "curd",
    "yogurt": "curd",
    "yoghurt": "curd",
    "milk": "milk",
    "doodh": "milk",
    "butter": "butter",
    "ghee": "ghee",
    "naan": "naan",
    "roti": "roti",
    "chapati": "roti",
    "paratha": "paratha",
    "rice": "cooked rice",
    "aloo": "boiled potato",
    "potato": "boiled potato",
    "chicken": "chicken breast",
    "fish": "fish",
    "egg": "egg",
    "coke": "soft drink",
    "cola": "soft drink",
    "soda": "soft drink",
    "momo": "dumpling",
    "momos": "dumpling",
    "bhaji": "mixed vegetable",
}


def _match_categories(query: str) -> list[str]:
    tokens = set(normalize_name(query).split())
    found: list[str] = []
    for category in _CATEGORY_PRIORITY:
        if tokens & _CATEGORY_TERMS[category]:
            found.append(category)
    return found


def _fallback_query(query: str, category: str) -> str:
    tokens = set(normalize_name(query).split())
    for token in tokens:
        if token in _TERM_QUERY and token in _CATEGORY_TERMS[category]:
            return _TERM_QUERY[token]
    # Prefer the most specific category word actually present in the query:
    # "sourdough loaf" should search sourdough, not generic bread.
    generic = {"bread", "curry", "sabzi", "bhaji", "vegetable", "fruit", "food", "dish"}
    specific = [
        token
        for token in tokens
        if token in _CATEGORY_TERMS[category] and token not in generic
    ]
    if specific:
        return max(specific, key=len)
    return _CATEGORY_QUERY[category]


def _category_fallback(
    nutrition: NutritionDB, item: dict[str, Any]
) -> dict[str, Any] | None:
    """Return the closest generic record for a recognizable food category."""

    # A generic fallback has no brand, so it must never stand in for a
    # branded/packaged item.  Branded items stay unresolved until searched.
    if (item.get("brand") or "").strip():
        return None
    query = str(item.get("canonical_name") or "")
    queries = _item_queries(item) or [query]
    categories: list[str] = []
    for value in queries:
        for category in _match_categories(value):
            if category not in categories:
                categories.append(category)
    for category in categories:
        preferred = _fallback_query(query, category)
        terms = [preferred]
        if preferred != _CATEGORY_QUERY[category]:
            terms.append(_CATEGORY_QUERY[category])
        for term in terms:
            probe = {**item, "canonical_name": term, "brand": None}
            raw = [
                *nutrition.recipe_candidates(term, limit=40),
                *nutrition.search_foods(term, limit=80),
            ]
            scored: list[dict[str, Any]] = []
            for candidate in raw:
                score = score_candidate(probe, candidate)
                if score is None:
                    continue
                scored.append(
                    {
                        **candidate,
                        "score": score,
                        "fallback": True,
                        "fallback_category": category,
                        "fallback_query": term,
                    }
                )
            if not scored:
                continue
            scored.sort(
                key=lambda cand: (
                    -float(cand["score"]),
                    -_source_priority(cand),
                    len(str(cand.get("name") or "")),
                )
            )
            chosen = scored[0]
            # Fallback confidence is intentionally below a real lexical match:
            # the user sees "approximate match" and can swap it in one tap.
            chosen["score"] = round(min(0.60, 0.50 + 0.04 * float(chosen["score"])), 4)
            return chosen
    return None


def _candidate_category_hit(candidate: dict[str, Any], categories: list[str]) -> bool:
    concepts = _concept_tokens(str(candidate.get("name") or ""))
    for alias in candidate.get("aliases") or []:
        concepts |= _concept_tokens(str(alias))
    if str(candidate.get("category") or ""):
        concepts |= _concept_tokens(str(candidate.get("category") or ""))
    return any(concepts & _CATEGORY_TERMS[category] for category in categories)


def _candidate_rank(candidate: dict[str, Any], query: str) -> tuple:
    name = str(candidate.get("name") or "")
    q = _concept_tokens(query)
    c = _concept_tokens(name)
    extra = len(c - q)
    return (
        -float(candidate.get("score") or 0.0),
        -_source_priority(candidate),
        extra,
        -float(candidate.get("confidence") or 0.0),
        len(name),
        name.casefold(),
    )


def _nutrition_candidates(
    nutrition: NutritionDB, item: dict[str, Any]
) -> list[dict[str, Any]]:
    query = str(item.get("canonical_name") or "")
    terms: list[str] = []
    for value in _item_queries(item) or [query]:
        concepts = _concept_tokens(value)
        expanded = " ".join(sorted(concepts)) if concepts else value
        for term in (value, expanded, _plural_query(value)):
            if normalize_name(term) and term not in terms:
                terms.append(term)
    raw: list[dict[str, Any]] = []
    for term in terms:
        raw.extend(nutrition.recipe_candidates(term, limit=80))
        raw.extend(nutrition.search_foods(term, limit=300))
    scored: list[dict[str, Any]] = []
    seen: set[str] = set()
    for candidate in raw:
        candidate_id = str(candidate.get("id") or "")
        if candidate_id and candidate_id in seen:
            continue
        score = score_candidate(item, candidate)
        if score is None:
            continue
        if candidate_id:
            seen.add(candidate_id)
        scored.append({**candidate, "score": score})
    scored.sort(key=lambda cand: _candidate_rank(cand, query))
    categories: list[str] = []
    for value in _item_queries(item) or [query]:
        for category in _match_categories(value):
            if category not in categories:
                categories.append(category)
    need_fallback = not scored or float(scored[0]["score"]) < LOW_SCORE
    if categories and scored:
        primary = categories[0]
        compatible = [
            candidate for candidate in scored if _candidate_category_hit(candidate, [primary])
        ]
        if compatible:
            scored = compatible
            need_fallback = float(scored[0]["score"]) < LOW_SCORE
        else:
            # A "sourdough loaf" must not win by matching "beef ... loaf".
            scored = []
            need_fallback = True
    if need_fallback:
        fallback = _category_fallback(nutrition, item)
        if fallback is not None:
            scored.append(fallback)
            scored.sort(key=lambda cand: _candidate_rank(cand, query))
    return scored


def _grams_range(grams: float, fraction: float = 0.15) -> list[float]:
    return [round(max(0.0, grams * (1 - fraction)), 1), round(grams * (1 + fraction), 1)]


_SCALE_FACTORS = {"g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237}


def _scale_grams(reading: dict[str, Any]) -> float | None:
    """Normalize a scale reading to grams; ignore tare-only readings."""

    if reading.get("tare"):
        return None
    unit = str(reading.get("unit") or "unknown").lower()
    value = reading.get("value")
    normalized: float | None = None
    if isinstance(value, (int, float)) and unit in _SCALE_FACTORS:
        normalized = float(value) * _SCALE_FACTORS[unit]
    grams = reading.get("grams")
    if isinstance(grams, (int, float)) and 0 < float(grams) < 20_000:
        grams = float(grams)
        # Prefer the explicit value+unit when the two disagree materially.
        if (
            normalized is not None
            and normalized > 0
            and abs(normalized - grams) / max(normalized, grams) > 0.10
        ):
            return normalized
        return grams
    return normalized if normalized and normalized > 0 else None


def _find_scale_reading(stage1: dict[str, Any], item: dict[str, Any]) -> dict[str, Any] | None:
    reading_id = item.get("scale_reading_id")
    temp_id = item.get("temp_id")
    for reading in stage1.get("scale_readings") or []:
        if _scale_grams(reading) is None:
            continue
        if reading_id and reading.get("reading_id") == reading_id:
            return reading
        if temp_id and reading.get("item_temp_id") == temp_id:
            return reading
    return None


def _label_has_nutrition(label: dict[str, Any]) -> bool:
    per_100g = label.get("per_100g") or {}
    per_serving = label.get("per_serving") or {}
    return bool(
        per_100g.get("energy_kcal") is not None
        or per_serving.get("energy_kcal") is not None
    )


def _find_label(stage1: dict[str, Any], item: dict[str, Any]) -> dict[str, Any] | None:
    label_id = item.get("label_id")
    temp_id = item.get("temp_id")
    for label in stage1.get("label_ocr") or []:
        usable = bool(label.get("net_weight_g")) or _label_has_nutrition(label)
        if not usable:
            continue
        if label_id and label.get("label_id") == label_id:
            return label
        if temp_id and label.get("item_temp_id") == temp_id:
            return label
    return None


def _label_per_100g(label: dict[str, Any]) -> dict[str, float] | None:
    """Normalize a label's nutrition to per-100g, including kJ → kcal."""
    keys = (
        "energy_kcal",
        "protein_g",
        "carb_g",
        "fat_g",
        "fiber_g",
        "sugar_g",
        "sodium_mg",
        "sat_fat_g",
        "trans_fat_g",
    )

    def clean(source: dict[str, Any]) -> dict[str, float]:
        out = {
            key: float(source[key])
            for key in keys
            if isinstance(source.get(key), (int, float))
        }
        if str(label.get("energy_basis")) == "kJ" and "energy_kcal" in out:
            out["energy_kcal"] = out["energy_kcal"] / 4.184
        return out

    per_100g = label.get("per_100g") or {}
    if per_100g and per_100g.get("energy_kcal") is not None:
        return clean(per_100g)

    per_serving = label.get("per_serving") or {}
    serving_g = float(label.get("serving_size_g") or 0)
    if serving_g <= 0:
        net_weight = float(label.get("net_weight_g") or 0)
        servings = float(label.get("servings_per_pack") or 0)
        if net_weight > 0 and servings > 0:
            serving_g = net_weight / servings
    if per_serving and per_serving.get("energy_kcal") is not None and serving_g > 0:
        factor = 100.0 / serving_g
        return {
            key: value * factor
            for key, value in clean(per_serving).items()
        }
    return None


def _manual_match(
    manual_weights: list[dict[str, Any]],
    item: dict[str, Any],
    used: set[int],
) -> dict[str, Any] | None:
    temp_id = str(item.get("temp_id") or "").lower()
    item_tokens = name_tokens(str(item.get("canonical_name") or ""))
    for index, manual in enumerate(manual_weights):
        if index in used:
            continue
        hint = str(manual.get("temp_id_or_hint") or "")
        normalized = normalize_name(hint)
        if hint.lower() == temp_id:
            used.add(index)
            return manual
        hint_tokens = name_tokens(hint)
        if hint_tokens and (hint_tokens <= item_tokens or normalized in normalize_name(
            str(item.get("canonical_name") or "")
        )):
            used.add(index)
            return manual
    return None


def _kitchenware_match(
    kitchenware: list[dict[str, Any]],
    kitchenware_ids: list[str],
    unit_hint: str,
) -> dict[str, Any] | None:
    wanted_type = {
        "katori": "bowl",
        "bowl": "bowl",
        "plate": "plate",
        "cup": "glass",
        "glass": "glass",
        "tbsp": "spoon",
        "tsp": "spoon",
    }.get(unit_hint)
    if not wanted_type:
        return None
    preferred = [item for item in kitchenware if item["id"] in kitchenware_ids]

    def matches(item: dict[str, Any]) -> bool:
        if not item.get("volume_ml"):
            return False
        if unit_hint == "katori":
            return item.get("type") == "katori" or "katori" in str(item.get("id"))
        return item.get("type") == wanted_type

    # Only a vessel the user actually selected (or that Stage 1 explicitly
    # anchored to) is evidence.  Falling back to the first glass in the
    # kitchenware list invented a 250 ml vessel for a square bowl and turned
    # 120 g of cantaloupe into 2.8 kg.
    for item in preferred:
        if matches(item):
            return item
    return None


def _resolve_mass(
    *,
    stage1: dict[str, Any],
    item: dict[str, Any],
    metadata: dict[str, Any],
    kitchenware: list[dict[str, Any]],
    nutrition: NutritionDB,
    used_manual: set[int],
) -> dict[str, Any]:
    visual_grams = float(item.get("grams") or 0)
    visual_range = item.get("grams_range") or _grams_range(visual_grams, 0.20)
    fraction = float(item.get("eaten_fraction", 1.0) or 1.0)
    warnings: list[str] = []
    flags: list[str] = []

    scale = _find_scale_reading(stage1, item)
    scale_grams = _scale_grams(scale) if scale else None
    if scale_grams is not None and scale_grams > 0:
        grams = scale_grams
        warning = grams_ratio_flag(grams, visual_grams)
        if warning:
            warnings.append(warning)
        return {
            "grams": round(grams, 1),
            "grams_range": _grams_range(grams, 0.03),
            "grams_source": "scale",
            "eaten_fraction": fraction,
            "evidence": f"Scale reading: {scale.get('raw_text') or grams}.",
            "warnings": warnings,
            "flags": flags,
        }

    label = _find_label(stage1, item)
    if label and label.get("net_weight_g"):
        grams = float(label["net_weight_g"])
        label_fraction = label.get("fraction_eaten")
        if label_fraction is not None:
            fraction = float(label_fraction)
        return {
            "grams": round(grams, 1),
            "grams_range": _grams_range(grams, 0.03),
            "grams_source": "label",
            "eaten_fraction": fraction,
            "evidence": f"Label net weight {grams:.0f} g.",
            "warnings": warnings,
            "flags": flags,
        }

    manual = _manual_match(
        metadata.get("manual_weights") or [], item, used_manual
    )
    if manual and float(manual.get("grams") or 0) > 0:
        grams = float(manual["grams"])
        warning = grams_ratio_flag(grams, visual_grams)
        if warning:
            warnings.append(warning)
        return {
            "grams": round(grams, 1),
            "grams_range": _grams_range(grams, 0.03),
            "grams_source": "manual",
            "eaten_fraction": fraction,
            "evidence": f"Manual weight {grams:.0f} g.",
            "warnings": warnings,
            "flags": flags,
        }

    unit_hint = str(item.get("unit_hint") or "unknown")
    kitchenware_ids = [str(value) for value in (metadata.get("kitchenware_ids") or [])]
    anchor_id = (stage1.get("reference_anchor") or {}).get("kitchenware_id")
    if isinstance(anchor_id, str) and anchor_id and anchor_id not in kitchenware_ids:
        kitchenware_ids.append(anchor_id)
    kitchen_item = _kitchenware_match(kitchenware, kitchenware_ids, unit_hint)
    if kitchen_item:
        count = max(1.0, float(item.get("count") or 1.0))
        density, estimated, density_basis = nutrition.density_for(
            str(item.get("canonical_name") or "")
        )
        volume = float(kitchen_item["volume_ml"]) * float(
            kitchen_item.get("fill_fraction") or 0.8
        )
        base = volume * density
        multiplier = 1.0
        if unit_hint in {"tbsp", "tsp"} and count > 1:
            # Four tablespoons of oil is four spoon-volumes.
            multiplier = min(20.0, count)
        elif unit_hint in {"katori", "bowl"} and 1 < count <= 6:
            # A count of pieces inside one bowl ("14 cubes") is not 14 bowls.
            # Apply the count only when it is closer to the visual mass.
            counted = base * count
            if visual_grams > 0 and abs(counted - visual_grams) < abs(
                base - visual_grams
            ):
                multiplier = count
        grams = base * multiplier
        visual_low = float(visual_range[0]) if visual_range else 0.0
        visual_high = float(visual_range[1]) if visual_range else 0.0
        conflict = (
            visual_grams > 0
            and visual_high > 0
            and not (visual_low * 0.33 <= grams <= visual_high * 3.0)
        )
        if conflict:
            # A vessel estimate that is wildly incompatible with the VLM's
            # own mass is not evidence.  Keep the visual mass and tell the
            # reviewer why; never turn a small bowl into kilograms.
            warnings.append(
                "Kitchenware volume and the visual mass estimate disagree; "
                "keeping the visual estimate."
            )
            flags.append("portion_conflict")
            return {
                "grams": round(visual_grams, 1),
                "grams_range": [
                    round(visual_low, 1),
                    round(visual_high, 1),
                ],
                "grams_source": "vlm",
                "eaten_fraction": fraction,
                "evidence": str(
                    item.get("evidence") or "Visual estimate from photos."
                ),
                "warnings": warnings,
                "flags": flags,
            }
        uncertainty = 0.25 if estimated else 0.15
        if estimated:
            flags.append("density_estimated")
        vessel_text = f"{multiplier:g} x " if multiplier != 1.0 else ""
        return {
            "grams": round(grams, 1),
            "grams_range": _grams_range(grams, uncertainty),
            "grams_source": "kitchenware",
            "eaten_fraction": fraction,
            "evidence": (
                f"{vessel_text}{kitchen_item['label']} at "
                f"{float(kitchen_item.get('fill_fraction') or 0.8):.2f} fill; "
                f"density {density:.2f} g/ml ({density_basis})."
            ),
            "warnings": warnings,
            "flags": flags,
        }

    return {
        "grams": round(visual_grams, 1),
        "grams_range": [
            round(float(visual_range[0]), 1),
            round(float(visual_range[1]), 1),
        ],
        "grams_source": "vlm",
        "eaten_fraction": fraction,
        "evidence": str(item.get("evidence") or "Visual estimate from photos."),
        "warnings": warnings,
        "flags": flags,
    }


def _candidate_summary(candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": candidate.get("id"),
        "name": candidate.get("name"),
        "kind": candidate.get("kind"),
        "source": candidate.get("source"),
        "score": candidate.get("score"),
        "fallback": bool(candidate.get("fallback")),
        "fallback_category": candidate.get("fallback_category"),
        "fallback_query": candidate.get("fallback_query"),
    }


def run_stage2(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    user_id: str,
    meal_id: str,
    stage1: dict[str, Any],
    metadata: dict[str, Any],
    kitchenware: list[dict[str, Any]],
) -> dict[str, Any]:
    nutrition = NutritionDB(settings.nutrition_db_path)
    grounded: list[dict[str, Any]] = []
    warnings: list[str] = list(stage1.get("warnings") or [])
    leftovers = stage1.get("leftovers") or {}
    leftover_fraction = 1.0
    used_manual: set[int] = set()
    if leftovers.get("present") and leftovers.get("fraction_eaten") is not None:
        leftover_fraction = clamp(float(leftovers["fraction_eaten"]), 0.0, 1.0)

    for item in stage1.get("items") or []:
        temp_id = str(item.get("temp_id") or new_id("temp"))
        personal = _personal_candidates(conn, user_id, item)
        nutrition_candidates = _nutrition_candidates(nutrition, item)
        query = str(item.get("canonical_name") or "")
        candidates = sorted(
            [*personal, *nutrition_candidates],
            key=lambda cand: _candidate_rank(cand, query),
        )[:8]
        best = candidates[0] if candidates else None

        label = _find_label(stage1, item)
        label_macros = _label_per_100g(label) if label else None
        if label is not None and label_macros:
            label_candidate = {
                "id": f"label:{label.get('label_id') or temp_id}",
                "kind": "label",
                "name": label.get("product_name") or item.get("canonical_name") or "Packaged item",
                "source": "label",
                "source_id": label.get("label_id"),
                "source_label": "Nutrition label",
                "per_100g": label_macros,
                "baseline_oil_g_per_100g": 0.0,
                "oil_basis": "included",
                "confidence": float(label.get("confidence") or 0.8),
                "score": 1.0,
            }
            candidates = [label_candidate, *candidates]
            best = label_candidate

        mass = _resolve_mass(
            stage1=stage1,
            item=item,
            metadata=metadata,
            kitchenware=kitchenware,
            nutrition=nutrition,
            used_manual=used_manual,
        )
        if leftover_fraction < 1.0:
            mass["eaten_fraction"] = round(
                clamp(float(mass["eaten_fraction"]) * leftover_fraction, 0.0, 1.0), 3
            )
        if float(mass["grams"]) <= 0:
            # A zero-gram component contributes nothing and is usually a
            # hallucinated garnish or a misread. Keep the warning, drop the row.
            warnings.append(
                f"Dropped {item.get('canonical_name') or 'an item'} with no usable weight."
            )
            continue
        warnings.extend(mass["warnings"])
        flags = list(mass["flags"])
        if leftover_fraction < 1.0:
            flags.append("leftover_adjustment")

        if best is None or float(best["score"]) < MIN_CHOOSE_SCORE:
            tier = "unresolved"
            grounded_item = {
                "temp_id": temp_id,
                "query": item.get("canonical_name"),
                "name": item.get("canonical_name") or "Unknown item",
                "matched_name": None,
                "source": "none",
                "source_id": None,
                "source_label": source_label("none"),
                "per_100g": None,
                "baseline_oil_g_per_100g": 0.0,
                "oil_basis": "unknown",
                "confidence": round(min(float(item.get("confidence") or 0.4), 0.35), 2),
                "grams": mass["grams"],
                "grams_range": mass["grams_range"],
                "grams_source": mass["grams_source"],
                "eaten_fraction": mass["eaten_fraction"],
                "helpings": 1.0,
                "unit": item.get("unit_hint"),
                "brand": item.get("brand"),
                "preparation": item.get("preparation"),
                "gravy": item.get("gravy"),
                "evidence": mass["evidence"],
                "flags": sorted({*flags, "unresolved"}),
            }
            warnings.append(
                f"No confident local match for {item.get('canonical_name')}; "
                "search or enter a food."
            )
        else:
            score = float(best["score"])
            accepted = score >= ACCEPT_SCORE
            if not accepted:
                flags.append("confirm_match")
            if best.get("fallback"):
                flags.extend(["confirm_match", "approximate_match"])
            elif score < LOW_SCORE:
                flags.append("approximate_match")
            if len(candidates) > 1:
                runner_up = float(candidates[1].get("score") or 0.0)
                if not best.get("fallback") and abs(score - runner_up) <= 0.015:
                    flags.append("ambiguous_match")
            confidence = round(
                clamp(0.55 * score + 0.45 * float(item.get("confidence") or 0.6)), 2
            )
            per_100g = best.get("per_100g") or {}
            tier = (
                "label"
                if best.get("kind") == "label"
                else (
                    "fallback"
                    if best.get("fallback")
                    else (
                        "personal"
                        if best.get("source") == "personal"
                        else ("recipe" if best.get("kind") == "recipe" else "food")
                    )
                )
            )
            query_name = str(item.get("canonical_name") or "")
            matched_name = str(best.get("name") or query_name)
            if best.get("fallback"):
                match_note = (
                    f'No exact record for "{query_name}"; used the closest '
                    f'{best.get("fallback_category")} record, "{matched_name}".'
                )
            elif not accepted:
                match_note = (
                    f'Best local match for "{query_name}" is "{matched_name}" '
                    f"(score {score:.2f}); check it."
                )
            else:
                match_note = f'Matched "{query_name}" to "{matched_name}".'
            grounded_item = {
                "temp_id": temp_id,
                "query": item.get("canonical_name"),
                "name": matched_name,
                "matched_name": matched_name,
                "source": best.get("source"),
                "source_id": best.get("id") or best.get("source_id"),
                "source_label": best.get("source_label")
                or source_label(best.get("source")),
                "per_100g": per_100g,
                "baseline_oil_g_per_100g": float(
                    best.get("baseline_oil_g_per_100g") or 0.0
                ),
                "oil_basis": best.get("oil_basis") or "unknown",
                "confidence": confidence,
                "grams": mass["grams"],
                "grams_range": mass["grams_range"],
                "grams_source": mass["grams_source"],
                "eaten_fraction": mass["eaten_fraction"],
                "helpings": 1.0,
                "unit": item.get("unit_hint"),
                "brand": item.get("brand"),
                "preparation": item.get("preparation"),
                "gravy": item.get("gravy"),
                "evidence": f"{mass['evidence']} {match_note}".strip(),
                "flags": sorted(set(flags)),
            }
            if "oil_estimate" not in grounded_item["flags"] and (
                best.get("oil_basis") == "unknown"
            ):
                grounded_item["flags"] = sorted(
                    {*grounded_item["flags"], "oil_estimate"}
                )
            if best.get("fallback"):
                warnings.append(
                    f'No exact local record for {query_name}; using the closest '
                    f'{best.get("fallback_category")} match, "{matched_name}".'
                )
        grounded.append(grounded_item)
        repo.add_grounding_trace(
            conn,
            {
                "id": new_id("gt"),
                "meal_id": meal_id,
                "item_temp_id": temp_id,
                "tier": tier,
                "query": item.get("canonical_name"),
                "candidates": [_candidate_summary(cand) for cand in candidates],
                "chosen": (
                    _candidate_summary(best) if best is not None and tier != "unresolved" else None
                ),
                "confidence": grounded_item["confidence"],
                "created_at": utc_now_iso(),
            },
        )

    return {
        "items": grounded,
        "warnings": list(dict.fromkeys(warnings)),
        "ambiguities": stage1.get("ambiguities") or [],
        "db_version": nutrition.db_version(),
        "nutrition_available": nutrition.available,
    }
