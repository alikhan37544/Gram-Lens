"""Stage 1 schema validation, repair-once, raw persistence, llm_calls."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from app.config import REPO_ROOT, Settings
from app.db import database, repo
from app.errors import AppError
from app.prompts.stage1 import load_stage1_schema
from app.providers.base import ProviderResult
from app.providers.mock import mock_stage1_payload
from app.providers.router import ProviderRouter
from app.stages.stage1_perception import run_stage1
from app.utils import new_id, utc_now_iso
from jsonschema import Draft202012Validator

from tests.conftest import TEST_HASH, png_image


def test_mock_payload_matches_canonical_schema() -> None:
    schema = load_stage1_schema()
    payload = mock_stage1_payload("dal and rice", 2)
    Draft202012Validator(schema).validate(payload)


def test_canonical_example_matches_schema() -> None:
    schema = load_stage1_schema()
    example = json.loads(
        (REPO_ROOT / "packages" / "contracts" / "examples" / "stage1.example.json").read_text(
            encoding="utf-8"
        )
    )
    Draft202012Validator(schema).validate(example)


def seed_meal(settings: Settings) -> str:
    database.init_db(settings)
    with database.transaction(settings) as conn:
        user = repo.first_user(conn)
        if user is None:
            user = repo.create_user(
                conn,
                user_id="user_test",
                email=None,
                password_hash=TEST_HASH,
                timezone="Asia/Kolkata",
            )
        meal = repo.create_meal(
            conn,
            {
                "id": new_id("meal"),
                "user_id": user["id"],
                "eaten_at": utc_now_iso(),
                "local_date": "2026-12-06",
                "status": "processing",
            },
        )
    return meal["id"]


class FakeAdapter:
    id = "mock"
    model = "fake-v1"

    def __init__(self, payloads: list[dict[str, Any] | None]) -> None:
        self.payloads = payloads
        self.calls = 0

    async def complete_json(self, **kwargs: Any) -> ProviderResult:
        index = min(self.calls, len(self.payloads) - 1)
        payload = self.payloads[index]
        self.calls += 1
        text = json.dumps(payload) if payload is not None else "not json"
        return ProviderResult(
            text=text,
            parsed=payload,
            provider=self.id,
            model=self.model,
            attempt=int(kwargs.get("attempt", 1)),
            latency_ms=1,
            usage={"prompt_tokens": 10, "completion_tokens": 5},
            cost_usd=0.0,
            raw={"fake": True},
        )


@pytest.mark.asyncio
async def test_mock_stage1_persists_raw_and_llm_call(settings: Settings) -> None:
    meal_id = seed_meal(settings)
    outcome = await run_stage1(
        settings,
        meal_id=meal_id,
        images=[png_image()],
        photo_roles=["top_down"],
        metadata={"note": "dal and rice"},
        kitchenware=[],
    )
    assert outcome.data["schema_version"] == "1.0"
    assert outcome.provider == "mock"
    assert outcome.cost_usd == 0.0
    assert outcome.attempts == 1
    assert outcome.raw_paths
    assert Path(outcome.raw_paths[0]).exists()  # noqa: ASYNC240
    raw = json.loads(
        Path(outcome.raw_paths[0]).read_text(encoding="utf-8")  # noqa: ASYNC240
    )
    assert raw["parsed"]["items"]
    with database.read_connection(settings) as conn:
        calls = conn.execute(
            "SELECT * FROM llm_calls WHERE meal_id = ?", (meal_id,)
        ).fetchall()
    assert len(calls) == 1
    assert calls[0]["provider"] == "mock"
    assert calls[0]["status"] == "ok"


@pytest.mark.asyncio
async def test_one_repair_after_invalid_schema(settings: Settings) -> None:
    meal_id = seed_meal(settings)
    valid = mock_stage1_payload("dal", 1)
    fake = FakeAdapter([{"bad": True}, valid])
    router = ProviderRouter(settings, adapters=[fake])
    outcome = await run_stage1(
        settings,
        meal_id=meal_id,
        images=[png_image()],
        photo_roles=["top_down"],
        metadata={"note": "dal"},
        kitchenware=[],
        router=router,
    )
    assert fake.calls == 2
    assert outcome.attempts == 2
    assert len(outcome.raw_paths) == 2
    assert outcome.data["items"][0]["canonical_name"] == "dal tadka"


@pytest.mark.asyncio
async def test_invalid_after_repair_raises_schema_invalid(settings: Settings) -> None:
    meal_id = seed_meal(settings)
    fake = FakeAdapter([{"bad": True}])
    router = ProviderRouter(settings, adapters=[fake])
    with pytest.raises(AppError) as excinfo:
        await run_stage1(
            settings,
            meal_id=meal_id,
            images=[png_image()],
            photo_roles=["top_down"],
            metadata={"note": "dal"},
            kitchenware=[],
            router=router,
        )
    assert excinfo.value.code == "schema_invalid"
    assert excinfo.value.status_code == 422
    assert fake.calls == 2
