"""Deterministic local provider for tests, demo flows, and offline dev."""

from __future__ import annotations

import json
import time
from typing import Any

from app.providers.base import ProviderError, ProviderResult

_ROLES = ["top_down", "angle_45", "scale", "label", "leftover", "other"]


def _photo(photo_id: str, role: str) -> dict[str, Any]:
    return {
        "photo_id": photo_id,
        "role": role,
        "quality": {"blur": "low", "glare": "none", "framing": "ok"},
        "observations": "Synthetic fixture image; a home-cooked Indian meal.",
    }


def _item(
    *,
    temp_id: str,
    name: str,
    local_names: list[str],
    grams: float,
    low: float,
    high: float,
    gravy: str,
    preparation: str,
    unit_hint: str,
    count: float,
    photo_id: str,
    hidden: list[str],
    confidence: float,
    box: list[float],
) -> dict[str, Any]:
    return {
        "temp_id": temp_id,
        "canonical_name": name,
        "local_names": local_names,
        "brand": None,
        "state": "cooked",
        "preparation": preparation,
        "gravy": gravy,
        "count": count,
        "unit_hint": unit_hint,
        "grams": grams,
        "grams_range": [low, high],
        "visible_fraction": 1.0,
        "eaten_fraction": 1.0,
        "label_id": None,
        "scale_reading_id": None,
        "photo_ids": [photo_id],
        "hidden_ingredients": hidden,
        "lookup_strategy": "recipe",
        "confidence": confidence,
        "evidence": "Synthetic mock: standard katori portion with visible fill level.",
        "box_norm": box,
    }


def mock_stage1_payload(note: str | None, image_count: int) -> dict[str, Any]:
    roles = [_ROLES[min(index, len(_ROLES) - 1)] for index in range(max(1, image_count))]
    photos = [_photo(f"p{index + 1}", role) for index, role in enumerate(roles)]
    primary = photos[0]["photo_id"]
    items = [
        _item(
            temp_id="i1",
            name="dal tadka",
            local_names=["dal", "dhal"],
            grams=170.0,
            low=140.0,
            high=200.0,
            gravy="semi_gravy",
            preparation="boiled",
            unit_hint="katori",
            count=1,
            photo_id=primary,
            hidden=["oil", "ghee"],
            confidence=0.82,
            box=[0.08, 0.18, 0.46, 0.62],
        ),
        _item(
            temp_id="i2",
            name="cooked rice",
            local_names=["rice", "chawal"],
            grams=140.0,
            low=110.0,
            high=170.0,
            gravy="dry",
            preparation="boiled",
            unit_hint="katori",
            count=1,
            photo_id=primary,
            hidden=[],
            confidence=0.86,
            box=[0.52, 0.18, 0.9, 0.62],
        ),
        _item(
            temp_id="i3",
            name="roti",
            local_names=["chapati", "phulka"],
            grams=60.0,
            low=45.0,
            high=75.0,
            gravy="dry",
            preparation="baked",
            unit_hint="roti",
            count=2,
            photo_id=primary,
            hidden=["ghee"],
            confidence=0.78,
            box=[0.18, 0.64, 0.82, 0.92],
        ),
    ]
    return {
        "schema_version": "1.0",
        "meal": {
            "title": "Dal, rice and roti",
            "cuisine_guess": "Indian",
            "eating_context": "home",
            "note_used": note,
        },
        "photos": photos,
        "scale_readings": [],
        "sequence": [],
        "reference_anchor": {
            "type": "kitchenware",
            "kitchenware_id": "katori_steel_150",
            "known_dimension_cm": 9.0,
            "known_volume_ml": 150.0,
            "confidence": 0.8,
            "notes": "Standard steel katori preset.",
        },
        "label_ocr": [],
        "items": items,
        "leftovers": {"present": False, "fraction_eaten": None, "notes": ""},
        "ambiguities": [],
        "warnings": ["Synthetic mock provider; not a real photo analysis."],
    }


class MockProvider:
    id = "mock"
    model = "mock-stage1-v1"

    def __init__(self, settings: object | None = None) -> None:
        del settings

    async def complete_json(
        self,
        *,
        system: str,
        user_text: str,
        images: list[bytes],
        schema: dict[str, Any],
        max_tokens: int,
        reasoning_effort: str = "none",
        session_id: str | None = None,
        attempt: int = 1,
    ) -> ProviderResult:
        del system, schema, max_tokens, reasoning_effort, session_id
        started = time.monotonic()
        note = ""
        marker = user_text.find('"note"')
        if marker >= 0:
            note = user_text[marker:]
        if "MOCK_FAIL" in user_text:
            raise ProviderError(
                "Mock provider refusal.", provider="mock", kind="refusal", retryable=False
            )
        if "MOCK_TIMEOUT" in user_text:
            raise ProviderError(
                "Mock provider timeout.", provider="mock", kind="timeout", retryable=True,
                timeout=True,
            )
        if "MOCK_INVALID" in user_text:
            text = "This is deliberately not JSON."
            parsed = None
        else:
            payload = mock_stage1_payload(note or None, len(images))
            text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            parsed = payload
        return ProviderResult(
            text=text,
            parsed=parsed,
            provider="mock",
            model=self.model,
            attempt=attempt,
            latency_ms=max(1, int((time.monotonic() - started) * 1000)),
            usage={"prompt_tokens": 640, "completion_tokens": 310, "cached_tokens": 0},
            cost_usd=0.0,
            allowance_usd=None,
            billing_source="free",
            raw={"mock": True},
        )
