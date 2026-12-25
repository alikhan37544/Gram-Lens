"""Capped web search for items local grounding could not resolve (ADR-022).

Two rules are load-bearing here:

1. A result is a **candidate for review**, never a grounding record. Nothing in
   this module writes meal items or feeds Stage 3 math.
2. Only an explicit "per 100 g" statement in the snippet is parsed into numbers.
   Blog prose ("a bowl has about 300 calories") is not converted into a
   per-100g value; the user gets a link and their own judgement.

The provider is Brave's Web Search API. Keys stay server-side, the daily call
cap is global, and no search happens when the feature is disabled.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import Settings
from app.db import database
from app.errors import AppError
from app.utils import utc_now_iso

_HTML_TAG = re.compile(r"<[^>]+>")
_PER_100G = re.compile(r"per\s*100\s*(?:g|gram|grams|ml)\b", re.IGNORECASE)
_KCAL = re.compile(r"(\d{2,4}(?:\.\d+)?)\s*(?:kcal|calories|cal)\b", re.IGNORECASE)
# Both "protein 9 g" and "9 g protein" appear in the wild.
_MACRO_G = re.compile(
    r"(\d{1,3}(?:\.\d+)?)\s*g\s*(protein|carbohydrate|carb|fat|fibre|fiber)\b",
    re.IGNORECASE,
)
_MACRO_AFTER = re.compile(
    r"(protein|carbohydrate|carb|fat|fibre|fiber)[^0-9]{0,12}(\d{1,3}(?:\.\d+)?)\s*g",
    re.IGNORECASE,
)
_MACRO_FIELD = {
    "protein": "protein_g",
    "carbohydrate": "carb_g",
    "carb": "carb_g",
    "fat": "fat_g",
    "fibre": "fiber_g",
    "fiber": "fiber_g",
}


@dataclass
class WebCandidate:
    title: str
    url: str
    domain: str
    snippet: str
    per_100g: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "domain": self.domain,
            "snippet": self.snippet,
            # Only present when the snippet itself said "per 100 g".
            "per_100g": self.per_100g or None,
        }


def _clean(text: str, limit: int = 400) -> str:
    cleaned = _HTML_TAG.sub(" ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:limit]


def _domain(url: str) -> str:
    match = re.match(r"https?://([^/]+)", url or "")
    return match.group(1).lower().removeprefix("www.") if match else ""


def parse_per_100g(snippet: str) -> dict[str, float]:
    """Extract nutrients only from an explicit per-100g statement."""

    if not _PER_100G.search(snippet):
        return {}
    values: dict[str, float] = {}
    if match := _KCAL.search(snippet):
        values["energy_kcal"] = float(match.group(1))
    for match in _MACRO_G.finditer(snippet):
        values.setdefault(_MACRO_FIELD[match.group(2).lower()], float(match.group(1)))
    for match in _MACRO_AFTER.finditer(snippet):
        values.setdefault(_MACRO_FIELD[match.group(1).lower()], float(match.group(2)))
    # A lone calorie number with no other macro is still useful, but a
    # physically implausible one is almost always a parsing artifact.
    if values.get("energy_kcal", 0) > 900:
        values.pop("energy_kcal", None)
    return values


def _cap_key() -> str:
    return f"search_calls_{utc_now_iso()[:10]}"


def reserve_search_call(settings: Settings) -> None:
    """Count the call before making it, so a crash cannot bypass the cap."""

    with database.transaction(settings) as conn:
        row = conn.execute(
            "SELECT value FROM app_meta WHERE key = ?", (_cap_key(),)
        ).fetchone()
        used = int(row["value"]) if row else 0
        if used >= settings.search_daily_call_cap:
            raise AppError(
                "rate_limited",
                "The daily web-lookup budget is used up. Try again tomorrow.",
                status_code=429,
                retryable=True,
            )
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?, ?)",
            (_cap_key(), str(used + 1)),
        )


async def brave_search(settings: Settings, query: str) -> list[WebCandidate]:
    if not settings.search_active:
        return []
    if not query.strip():
        raise AppError("bad_request", "A search query is required.", status_code=400)
    timeout = settings.search_timeout_seconds
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.get(
                settings.search_base_url,
                params={"q": query.strip(), "count": settings.search_max_results},
                headers={
                    "Accept": "application/json",
                    "X-Subscription-Token": (
                        settings.search_api_key.get_secret_value()
                        if settings.search_api_key
                        else ""
                    ),
                },
            )
    except httpx.HTTPError as exc:
        raise AppError(
            "provider_error",
            "The web lookup service did not respond. Try again.",
            status_code=502,
            retryable=True,
        ) from exc
    if response.status_code == 429:
        raise AppError(
            "rate_limited", "The web lookup quota is exhausted.", status_code=429, retryable=True
        )
    if response.status_code != 200:
        raise AppError(
            "provider_error", "The web lookup failed.", status_code=502, retryable=True
        )
    payload = response.json()
    results = ((payload.get("web") or {}).get("results") or [])[: settings.search_max_results]
    candidates: list[WebCandidate] = []
    for item in results:
        url = str(item.get("url") or "")
        if not url.startswith("https://"):
            continue
        snippet = _clean(str(item.get("description") or item.get("extra_snippets") or ""))
        candidates.append(
            WebCandidate(
                title=_clean(str(item.get("title") or ""), 160),
                url=url,
                domain=_domain(url),
                snippet=snippet,
                per_100g=parse_per_100g(snippet),
            )
        )
    return candidates


def search_usage(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT value FROM app_meta WHERE key = ?", (_cap_key(),)
    ).fetchone()
    return int(row["value"]) if row else 0
