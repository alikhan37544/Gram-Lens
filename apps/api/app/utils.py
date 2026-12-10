"""Small shared helpers: IDs, time, names, JSON."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

_NAME_SPLIT = re.compile(r"[^a-z0-9]+")
_DROP_TOKENS = {
    "a",
    "an",
    "and",
    "the",
    "with",
    "of",
    "home",
    "homemade",
    "fresh",
    "cooked",
    # Generic labels carry no food identity; keeping them makes an unknown
    # item match every composite row ("Kraft ... food ...").
    "food",
    "foods",
    "dish",
    "dishes",
    "item",
    "items",
    "mystery",
    "unknown",
    "thing",
    "stuff",
    # Shape/cut descriptors do not change composition; VLMs append them often.
    "sliced",
    "diced",
    "cubed",
    "chopped",
    "grated",
    "shredded",
    "minced",
    "pieces",
    "chunks",
    "strips",
    "halves",
}


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_now_iso() -> str:
    return utc_now().isoformat(timespec="seconds")


def local_date_for(eaten_at: str | datetime, tz_name: str) -> str:
    dt = parse_datetime(eaten_at, tz_name)
    try:
        tz = ZoneInfo(tz_name)
    except Exception:  # noqa: BLE001 - invalid tz falls back to settings tz upstream
        tz = UTC
    return dt.astimezone(tz).date().isoformat()


def parse_datetime(value: str | datetime, tz_name: str) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"Invalid ISO-8601 timestamp: {value!r}") from exc
    if dt.tzinfo is None:
        try:
            dt = dt.replace(tzinfo=ZoneInfo(tz_name))
        except Exception:  # noqa: BLE001
            dt = dt.replace(tzinfo=UTC)
    return dt


def normalize_name(name: str) -> str:
    text = (name or "").lower().replace("&", " and ")
    tokens = [tok for tok in _NAME_SPLIT.split(text) if tok and tok not in _DROP_TOKENS]
    return " ".join(tokens)


def name_tokens(name: str) -> set[str]:
    return set(normalize_name(name).split())


def json_dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def json_loads(value: str | None, default: object) -> object:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


