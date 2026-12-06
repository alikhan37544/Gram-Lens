"""Stage 3 — deterministic nutrition math. Pure functions only."""

from __future__ import annotations

from typing import Any

from app.utils import clamp

OIL_TARGETS_PER_100G: dict[str, dict[str, float]] = {
    "dry": {"light": 2.0, "standard": 4.0, "rich": 6.0},
    "semi_gravy": {"light": 2.5, "standard": 5.0, "rich": 8.0},
    "gravy": {"light": 3.0, "standard": 6.0, "rich": 10.0},
    "plain": {"light": 0.5, "standard": 1.5, "rich": 3.0},
}
RESTAURANT_OIL_ADD_PER_100G = 4.0
MACRO_UNCERTAINTY = 0.10
OIL_UNCERTAINTY = 0.30

_PLAIN_TOKENS = {"rice", "chawal", "roti", "chapati", "phulka", "plain", "idli", "curd", "dahi"}
_RESTAURANT_TOKENS = {"restaurant", "dhaba", "hotel"}
_NO_OIL_TOKENS = {
    "milk",
    "doodh",
    "curd",
    "dahi",
    "yogurt",
    "yoghurt",
    "chai",
    "tea",
    "coffee",
    "juice",
    "water",
    "egg",
    "sugar",
    "honey",
}


def _num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _macro(per_100g: dict[str, Any] | None, key: str) -> float:
    if not per_100g:
        return 0.0
    return _num(per_100g.get(key))


def oil_category(name: str, gravy: str | None = None) -> str:
    tokens = {tok for tok in (name or "").lower().replace("-", " ").split() if tok}
    if gravy == "semi":
        return "semi_gravy"
    if gravy in OIL_TARGETS_PER_100G:
        return str(gravy)
    if gravy == "none":
        return "plain"
    if tokens & _PLAIN_TOKENS:
        return "plain"
    return "semi_gravy"


def oil_target_per_100g(
    *, name: str, gravy: str | None, level: str, eating_context: str = "home"
) -> float:
    category = oil_category(name, gravy)
    by_level = OIL_TARGETS_PER_100G[category]
    target = by_level.get(level, by_level["standard"])
    name_tokens_set = set(name.lower().replace("-", " ").split())
    if eating_context == "restaurant" or name_tokens_set & _RESTAURANT_TOKENS:
        target += RESTAURANT_OIL_ADD_PER_100G
    return target


def compute_oil_delta(
    *,
    target_oil_g_per_100g: float,
    baseline_oil_g_per_100g: float,
    dish_grams: float,
    oil_basis: str,
    level: str = "standard",
    name: str = "",
    gravy: str | None = None,
) -> float:
    """Absolute oil delta for the whole consumed dish.

    The recipe/record fat already includes its baseline oil. Adding that oil
    again at "standard" is the main double-counting failure, so:

    - included: standard/light add nothing; rich adds only the extra above the
      recipe baseline.
    - none: nothing. Plain foods, drinks, and raw ingredients are not cooked in
      an unknown amount of fat.
    - unknown: add the target only when the dish plausibly has a gravy; a
      missing/"none" gravy or a drink token adds nothing.

    Callers must flag the estimate whenever ``unknown`` adds oil.
    """

    if dish_grams <= 0:
        return 0.0
    level = (level or "standard").lower()
    if oil_basis == "none":
        return 0.0
    if oil_basis == "included":
        if level != "rich":
            return 0.0
        delta_per_100g = max(
            0.0, target_oil_g_per_100g - max(0.0, baseline_oil_g_per_100g)
        )
    else:
        if target_oil_g_per_100g <= 0:
            return 0.0
        tokens = {
            tok for tok in (name or "").lower().replace("-", " ").split() if tok
        }
        if gravy in {None, "", "unknown", "none"} or tokens & _NO_OIL_TOKENS:
            return 0.0
        delta_per_100g = max(0.0, target_oil_g_per_100g)
    return delta_per_100g * dish_grams / 100.0


def effective_grams(grams: float, eaten_fraction: float) -> float:
    return max(0.0, grams) * clamp(eaten_fraction)


def energy_check(per_100g: dict[str, Any] | None) -> tuple[bool, float]:
    """Return (mismatch, derived_kcal) for the 4/4/9 identity."""

    if not per_100g:
        return False, 0.0
    protein = _macro(per_100g, "protein_g")
    carb = _macro(per_100g, "carb_g")
    fat = _macro(per_100g, "fat_g")
    labeled = _macro(per_100g, "energy_kcal")
    derived = 4.0 * protein + 4.0 * carb + 9.0 * fat
    if labeled <= 0 or derived <= 0:
        return False, derived
    # A 20% relative check alone flags every high-fiber vegetable: spinach is
    # 23 kcal but 4P+4C+9F gives ~29 kcal. A few kcal of fiber/rounding is not
    # a data error, so allow 8 kcal absolute before flagging.
    return abs(derived - labeled) > max(8.0, labeled * 0.20), derived


def _grams_bounds(grams: float, grams_range: list[float] | None) -> tuple[float, float]:
    if grams_range and len(grams_range) == 2:
        low, high = _num(grams_range[0]), _num(grams_range[1])
        if low > high:
            low, high = high, low
        low, high = max(0.0, low), max(0.0, high)
    else:
        low, high = max(0.0, grams * 0.85), max(0.0, grams * 1.15)
    # A schema-valid but nonsensical range must never exclude the estimate.
    return min(low, max(0.0, grams)), max(high, max(0.0, grams))


def _ranges(
    *,
    per_100g: dict[str, Any] | None,
    grams: float,
    grams_range: list[float] | None,
    eaten_fraction: float,
    oil_delta_g: float,
) -> dict[str, list[float]]:
    low_g, high_g = _grams_bounds(grams, grams_range)
    low_g = effective_grams(low_g, eaten_fraction)
    high_g = effective_grams(high_g, eaten_fraction)
    oil_low = oil_delta_g * (1.0 - OIL_UNCERTAINTY)
    oil_high = oil_delta_g * (1.0 + OIL_UNCERTAINTY)

    def macro_range(key: str) -> tuple[float, float]:
        value = _macro(per_100g, key)
        low = low_g * value * (1.0 - MACRO_UNCERTAINTY) / 100.0
        high = high_g * value * (1.0 + MACRO_UNCERTAINTY) / 100.0
        return low, high

    protein_low, protein_high = macro_range("protein_g")
    carb_low, carb_high = macro_range("carb_g")
    fat_low, fat_high = macro_range("fat_g")
    energy_low, energy_high = macro_range("energy_kcal")
    return {
        "kcal": [round(energy_low + oil_low * 9.0, 1), round(energy_high + oil_high * 9.0, 1)],
        "protein_g": [round(protein_low, 1), round(protein_high, 1)],
        "carb_g": [round(carb_low, 1), round(carb_high, 1)],
        "fat_g": [round(fat_low + oil_low, 1), round(fat_high + oil_high, 1)],
    }


def _mass_confidence(source: str) -> float:
    return {
        "scale": 1.0,
        "label": 0.98,
        "manual": 0.96,
        "kitchenware": 0.82,
        "vlm": 0.68,
    }.get(source, 0.68)


def _confidence(
    base: float, grams: float, grams_range: list[float] | None, grams_source: str
) -> float:
    low, high = _grams_bounds(grams, grams_range)
    relative_half = (high - low) / (2.0 * max(grams, 1.0))
    range_factor = 1.0 - min(0.25, relative_half * 0.4)
    mass_factor = 0.95 + 0.05 * _mass_confidence(grams_source)
    value = clamp(base, 0.0, 1.0) * (0.95 + 0.05 * range_factor) * mass_factor
    return round(clamp(value), 2)


def _assemble(
    *,
    per_100g: dict[str, Any] | None,
    grams: float,
    grams_range: list[float] | None,
    eaten_fraction: float,
    oil_delta_g: float,
    source: str,
    grams_source: str,
    base_confidence: float,
    flags: list[str],
    warnings: list[str],
    confidence_override: float | None = None,
) -> dict[str, Any]:
    if not per_100g or source == "none":
        low, high = _grams_bounds(grams, grams_range)
        return {
            "per_100g": None,
            "grams": round(grams, 1),
            "grams_range": [round(low, 1), round(high, 1)],
            "eaten_fraction": round(eaten_fraction, 3),
            "effective_grams": round(effective_grams(grams, eaten_fraction), 1),
            "grams_source": grams_source,
            "kcal": 0.0,
            "kcal_range": [0.0, 0.0],
            "protein_g": 0.0,
            "carb_g": 0.0,
            "fat_g": 0.0,
            "fiber_g": 0.0,
            "sodium_mg": 0.0,
            "sugar_g": 0.0,
            "sat_fat_g": 0.0,
            "trans_fat_g": 0.0,
            "oil_delta_g": 0.0,
            "confidence": (
                round(clamp(confidence_override), 2)
                if confidence_override is not None
                else round(min(clamp(base_confidence), 0.35), 2)
            ),
            "flags": sorted({*flags, "unresolved"}),
            "warnings": warnings,
            "ranges": {},
        }

    effective = effective_grams(grams, eaten_fraction)
    protein = _macro(per_100g, "protein_g") * effective / 100.0
    carb = _macro(per_100g, "carb_g") * effective / 100.0
    fat = _macro(per_100g, "fat_g") * effective / 100.0
    fiber = _macro(per_100g, "fiber_g") * effective / 100.0
    sodium = _macro(per_100g, "sodium_mg") * effective / 100.0
    sugar = _macro(per_100g, "sugar_g") * effective / 100.0
    sat_fat = _macro(per_100g, "sat_fat_g") * effective / 100.0
    trans_fat = _macro(per_100g, "trans_fat_g") * effective / 100.0
    food_kcal = _macro(per_100g, "energy_kcal") * effective / 100.0
    oil_kcal = oil_delta_g * 9.0
    kcal = food_kcal + oil_kcal
    fat_with_oil = fat + oil_delta_g

    mismatch, derived = energy_check(per_100g)
    all_flags = set(flags)
    all_warnings = list(warnings)
    if oil_delta_g > 0.01:
        all_flags.add("oil_adjusted")
    if mismatch:
        all_flags.add("energy_mismatch")
        all_warnings.append(
            "Published energy does not match 4P+4C+9F; the published value is shown."
        )
    if derived and _macro(per_100g, "energy_kcal") <= 0:
        all_warnings.append("Energy was missing; macros are shown without a calorie value.")

    ranges = _ranges(
        per_100g=per_100g,
        grams=grams,
        grams_range=grams_range,
        eaten_fraction=eaten_fraction,
        oil_delta_g=oil_delta_g,
    )
    low, high = _grams_bounds(grams, grams_range)
    return {
        "per_100g": dict(per_100g),
        "grams": round(grams, 1),
        "grams_range": [round(low, 1), round(high, 1)],
        "eaten_fraction": round(eaten_fraction, 3),
        "effective_grams": round(effective, 1),
        "grams_source": grams_source,
        "kcal": round(kcal, 1),
        "kcal_range": ranges["kcal"],
        "protein_g": round(protein, 1),
        "carb_g": round(carb, 1),
        "fat_g": round(fat_with_oil, 1),
        "fiber_g": round(fiber, 1),
        "sodium_mg": round(sodium, 1),
        "sugar_g": round(sugar, 1),
        "sat_fat_g": round(sat_fat, 1),
        "trans_fat_g": round(trans_fat, 1),
        "oil_delta_g": round(oil_delta_g, 1),
        "confidence": (
            round(clamp(confidence_override), 2)
            if confidence_override is not None
            else _confidence(base_confidence, grams, grams_range, grams_source)
        ),
        "flags": sorted(all_flags),
        "warnings": all_warnings,
        "ranges": ranges,
    }


def compute_item(
    item: dict[str, Any],
    *,
    meal_oil_level: str = "standard",
    eating_context: str = "home",
) -> dict[str, Any]:
    """Compute one grounded item (food + oil delta), pure function."""

    name = str(item.get("name") or "")
    per_100g = item.get("per_100g")
    grams = _num(item.get("grams"))
    grams_range = item.get("grams_range")
    fraction = clamp(_num(item.get("eaten_fraction", 1.0), 1.0))
    source = str(item.get("source") or "none")
    grams_source = str(item.get("grams_source") or "vlm")
    base_confidence = _num(item.get("confidence"), 0.5)
    flags = list(item.get("flags") or [])
    warnings = list(item.get("warnings") or [])

    oil_level = str(item.get("oil_level") or meal_oil_level)
    oil_basis = str(item.get("oil_basis") or "unknown")
    baseline = _num(item.get("baseline_oil_g_per_100g"))

    if source in {"label", "packaged"}:
        oil_delta = 0.0
    else:
        target = oil_target_per_100g(
            name=name,
            gravy=item.get("gravy"),
            level=oil_level,
            eating_context=eating_context,
        )
        oil_delta = compute_oil_delta(
            target_oil_g_per_100g=target,
            baseline_oil_g_per_100g=baseline,
            dish_grams=effective_grams(grams, fraction),
            oil_basis=oil_basis,
            level=oil_level,
            name=name,
            gravy=item.get("gravy"),
        )
        if oil_basis == "unknown" and oil_delta > 0.01:
            flags = [*flags, "oil_estimate"]
            warnings = [
                *warnings,
                "Oil is estimated. Adjust if the dish was richer or lighter.",
            ]

    result = _assemble(
        per_100g=per_100g,
        grams=grams,
        grams_range=grams_range,
        eaten_fraction=fraction,
        oil_delta_g=oil_delta,
        source=source,
        grams_source=grams_source,
        base_confidence=base_confidence,
        flags=flags,
        warnings=warnings,
    )
    result["oil_basis"] = oil_basis
    result["oil_level"] = oil_level
    return result


def compute_from_stored(
    *,
    name: str,
    per_100g: dict[str, Any] | None,
    grams: float,
    grams_range: list[float] | None,
    eaten_fraction: float,
    oil_delta_g: float,
    oil_basis: str,
    source: str,
    grams_source: str,
    confidence: float,
    flags: list[str] | None = None,
) -> dict[str, Any]:
    """Rebuild an item response from persisted values (no re-estimation)."""

    warnings: list[str] = []
    if oil_basis == "unknown" and oil_delta_g > 0.01:
        warnings.append("Oil is estimated. Adjust if the dish was richer or lighter.")
    result = _assemble(
        per_100g=per_100g,
        grams=grams,
        grams_range=grams_range,
        eaten_fraction=eaten_fraction,
        oil_delta_g=oil_delta_g,
        source=source,
        grams_source=grams_source,
        base_confidence=confidence,
        flags=list(flags or []),
        warnings=warnings,
        confidence_override=confidence,
    )
    result["oil_basis"] = oil_basis
    return result


_EMPTY_TOTALS = {
    "kcal": 0.0,
    "protein_g": 0.0,
    "carb_g": 0.0,
    "fat_g": 0.0,
    "fiber_g": 0.0,
    "sodium_mg": 0.0,
}


def compute_totals(items: list[dict[str, Any]]) -> tuple[dict[str, float], dict[str, list[float]]]:
    totals = dict(_EMPTY_TOTALS)
    ranges: dict[str, list[float]] = {
        "kcal": [0.0, 0.0],
        "protein_g": [0.0, 0.0],
        "carb_g": [0.0, 0.0],
        "fat_g": [0.0, 0.0],
    }
    for item in items:
        totals["kcal"] += _num(item.get("kcal"))
        totals["protein_g"] += _num(item.get("protein_g"))
        totals["carb_g"] += _num(item.get("carb_g"))
        totals["fat_g"] += _num(item.get("fat_g"))
        totals["fiber_g"] += _num(item.get("fiber_g"))
        totals["sodium_mg"] += _num(item.get("sodium_mg"))
        item_range = item.get("kcal_range") or [0.0, 0.0]
        ranges["kcal"][0] += _num(item_range[0])
        ranges["kcal"][1] += _num(item_range[1])
        for key in ("protein_g", "carb_g", "fat_g"):
            item_ranges = (item.get("ranges") or {}).get(key)
            if item_ranges:
                ranges[key][0] += _num(item_ranges[0])
                ranges[key][1] += _num(item_ranges[1])
    totals = {key: round(value, 1) for key, value in totals.items()}
    ranges = {
        key: [round(value[0], 1), round(value[1], 1)] for key, value in ranges.items()
    }
    return totals, ranges


def compute_meal(
    items: list[dict[str, Any]],
    *,
    oil_level: str = "standard",
    eating_context: str = "home",
    ambiguities: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    computed = [
        compute_item(item, meal_oil_level=oil_level, eating_context=eating_context)
        for item in items
    ]
    totals, totals_range = compute_totals(computed)
    warnings: list[str] = []
    for item in computed:
        for warning in item.get("warnings", []):
            if warning not in warnings:
                warnings.append(warning)
    unresolved = sum(1 for item in computed if "unresolved" in item.get("flags", []))
    if unresolved:
        warnings.append(f"{unresolved} item(s) need a food match before the total is final.")
    if any("oil_estimate" in item.get("flags", []) for item in computed) and not any(
        "Oil is estimated" in warning for warning in warnings
    ):
        warnings.append("Oil is estimated. Adjust if the dish was richer or lighter.")
    return {
        "items": computed,
        "totals": totals,
        "totals_range": totals_range,
        "warnings": warnings,
        "ambiguities": ambiguities or [],
    }


def display_kcal(value: float) -> float:
    """Calories round to the nearest 5 for display only."""

    return float(round(value / 5.0) * 5)


def grams_ratio_flag(scale_grams: float, visual_grams: float) -> str | None:
    if scale_grams <= 0 or visual_grams <= 0:
        return None
    ratio = scale_grams / visual_grams
    diff = abs(scale_grams - visual_grams) / max(scale_grams, visual_grams)
    if ratio < 0.5 or ratio > 2.0 or diff > 0.35:
        return (
            f"Scale ({scale_grams:.0f} g) and visual estimate ({visual_grams:.0f} g) "
            "differ; scale was used."
        )
    return None


