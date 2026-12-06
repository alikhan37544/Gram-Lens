"""Provider router: primary retry, opt-in fallback, cost caps. No network."""

from __future__ import annotations

from typing import Any

import pytest
from app.config import Settings
from app.providers.base import ProviderError, ProviderResult
from app.providers.router import CostBudget, ProviderRouter, build_providers


class FakeAdapter:
    def __init__(self, name: str, *, fail: str | None = None, cost: float = 0.0) -> None:
        self.id = name
        self.model = f"{name}-model"
        self.fail = fail
        self.cost = cost
        self.calls = 0

    async def complete_json(self, **kwargs: Any) -> ProviderResult:
        self.calls += 1
        if self.fail == "retryable":
            raise ProviderError("upstream 500", provider=self.id, retryable=True)
        if self.fail == "fatal":
            raise ProviderError("bad request", provider=self.id, retryable=False)
        return ProviderResult(
            text='{"ok": true}',
            parsed={"ok": True},
            provider=self.id,
            model=self.model,
            attempt=int(kwargs.get("attempt", 1)),
            latency_ms=1,
            usage={"prompt_tokens": 10, "completion_tokens": 2},
            cost_usd=self.cost,
        )


async def call(router: ProviderRouter) -> Any:
    return await router.complete_json(
        system="s",
        user_text="u",
        images=[],
        schema={"type": "object"},
        max_tokens=128,
    )


@pytest.mark.asyncio
async def test_primary_retries_once_then_falls_back(settings: Settings) -> None:
    primary = FakeAdapter("mock", fail="retryable")
    fallback = FakeAdapter("fallback")
    router = ProviderRouter(settings, adapters=[primary, fallback])
    outcome = await call(router)
    assert primary.calls == 2
    assert fallback.calls == 1
    assert outcome.fallback_used is True
    assert outcome.result.provider == "fallback"
    assert outcome.attempts == 3


@pytest.mark.asyncio
async def test_non_retryable_error_does_not_fall_back(settings: Settings) -> None:
    primary = FakeAdapter("mock", fail="fatal")
    fallback = FakeAdapter("fallback")
    router = ProviderRouter(settings, adapters=[primary, fallback])
    with pytest.raises(ProviderError) as excinfo:
        await call(router)
    assert excinfo.value.retryable is False
    assert primary.calls == 1
    assert fallback.calls == 0


@pytest.mark.asyncio
async def test_primary_success_has_no_fallback(settings: Settings) -> None:
    primary = FakeAdapter("mock", cost=0.0002)
    fallback = FakeAdapter("fallback")
    router = ProviderRouter(settings, adapters=[primary, fallback])
    outcome = await call(router)
    assert fallback.calls == 0
    assert outcome.fallback_used is False
    assert router.budget.meal_spent == pytest.approx(0.0002)


@pytest.mark.asyncio
async def test_monthly_cost_cap_blocks_calls(settings: Settings) -> None:
    primary = FakeAdapter("mock")
    budget = CostBudget(
        monthly_spent=settings.monthly_cost_cap_usd,
        monthly_cap=settings.monthly_cost_cap_usd,
        daily_cap=settings.daily_cost_cap_usd,
        meal_cap=settings.max_cost_per_meal_usd,
    )
    router = ProviderRouter(settings, adapters=[primary], budget=budget)
    with pytest.raises(ProviderError) as excinfo:
        await call(router)
    assert excinfo.value.kind == "cost_cap"
    assert primary.calls == 0


@pytest.mark.asyncio
async def test_per_meal_cap_blocks_calls(settings: Settings) -> None:
    primary = FakeAdapter("mock")
    budget = CostBudget(
        meal_spent=settings.max_cost_per_meal_usd,
        monthly_cap=settings.monthly_cost_cap_usd,
        daily_cap=settings.daily_cost_cap_usd,
        meal_cap=settings.max_cost_per_meal_usd,
    )
    router = ProviderRouter(settings, adapters=[primary], budget=budget)
    with pytest.raises(ProviderError, match="cost cap"):
        await call(router)
    assert primary.calls == 0


def test_build_providers_uses_configured_chain(settings: Settings) -> None:
    providers = build_providers(settings)
    assert [provider.id for provider in providers] == ["mock"]
