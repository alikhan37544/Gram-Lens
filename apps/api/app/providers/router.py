"""Provider routing: primary retry, opt-in fallbacks, deadline, cost caps."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings
from app.providers.base import ProviderError, ProviderResult, VLMProvider
from app.providers.deepinfra import DeepInfraProvider
from app.providers.mimo import MiMoProvider
from app.providers.mock import MockProvider
from app.providers.opencode_go import OpenCodeGoProvider


@dataclass
class CostBudget:
    daily_spent: float = 0.0
    monthly_spent: float = 0.0
    daily_cap: float = 0.50
    monthly_cap: float = 10.0
    meal_cap: float = 0.005
    meal_spent: float = 0.0
    last_error: str | None = None

    def check(self) -> None:
        if self.monthly_spent >= self.monthly_cap:
            self.last_error = "Monthly cost cap reached; switching to local-only mode."
            raise ProviderError(self.last_error, kind="cost_cap", retryable=False)
        if self.daily_spent >= self.daily_cap:
            self.last_error = "Daily cost cap reached; try again tomorrow."
            raise ProviderError(self.last_error, kind="cost_cap", retryable=False)
        if self.meal_spent >= self.meal_cap:
            self.last_error = "Per-meal cost cap reached; keeping the partial draft."
            raise ProviderError(self.last_error, kind="cost_cap", retryable=False)

    def record(self, cost_usd: float | None) -> None:
        cost = float(cost_usd or 0.0)
        self.meal_spent += cost
        self.daily_spent += cost
        self.monthly_spent += cost


@dataclass
class RouterOutcome:
    result: ProviderResult
    fallback_used: bool
    attempts: int
    errors: list[str] = field(default_factory=list)


def build_providers(settings: Settings) -> list[VLMProvider]:
    """Build the ordered chain [primary, ...opted-in fallbacks]."""

    factories = {
        "deepinfra": DeepInfraProvider,
        "mimo": MiMoProvider,
        "opencode_go": OpenCodeGoProvider,
        "mock": MockProvider,
    }
    providers: list[VLMProvider] = [factories[settings.vlm_provider](settings)]
    if settings.allow_fallbacks:
        for name in settings.fallback_providers:
            if name == settings.vlm_provider:
                continue
            providers.append(factories[name](settings))
    return providers


class ProviderRouter:
    def __init__(
        self,
        settings: Settings,
        *,
        adapters: list[VLMProvider] | None = None,
        budget: CostBudget | None = None,
        on_call: Callable[[ProviderResult], None] | None = None,
        deadline_seconds: float | None = None,
    ) -> None:
        self.settings = settings
        self.adapters = adapters if adapters is not None else build_providers(settings)
        if not self.adapters:
            raise ProviderError("No model providers are configured.", kind="config",
                                retryable=False)
        self.budget = budget or CostBudget(
            daily_cap=settings.daily_cost_cap_usd,
            monthly_cap=settings.monthly_cost_cap_usd,
            meal_cap=settings.max_cost_per_meal_usd,
        )
        self.on_call = on_call
        self.deadline_seconds = deadline_seconds or settings.vlm_total_timeout_seconds

    @property
    def primary_id(self) -> str:
        return self.adapters[0].id

    def _notify(self, result: ProviderResult) -> None:
        if self.on_call is not None:
            try:
                self.on_call(result)
            except Exception:  # noqa: BLE001 - logging must not break inference
                pass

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
    ) -> RouterOutcome:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.deadline_seconds
        errors: list[str] = []
        attempts = 0
        last_error: ProviderError | None = None

        for index, adapter in enumerate(self.adapters):
            is_primary = index == 0
            max_attempts = (self.settings.vlm_max_retries + 1) if is_primary else 1
            for provider_attempt in range(1, max_attempts + 1):
                try:
                    self.budget.check()
                except ProviderError as exc:
                    last_error = exc
                    errors.append(exc.message)
                    raise
                remaining = deadline - loop.time()
                if remaining <= 0.05:
                    last_error = ProviderError(
                        "Overall provider deadline exceeded.",
                        provider=adapter.id,
                        kind="deadline",
                        retryable=True,
                        timeout=True,
                    )
                    errors.append(last_error.message)
                    self._notify(
                        ProviderResult(
                            text="",
                            provider=adapter.id,
                            model=getattr(adapter, "model", "unknown"),
                            attempt=provider_attempt,
                            error=last_error.message,
                        )
                    )
                    raise last_error

                attempts += 1
                started = time.monotonic()
                try:
                    result = await asyncio.wait_for(
                        adapter.complete_json(
                            system=system,
                            user_text=user_text,
                            images=images,
                            schema=schema,
                            max_tokens=max_tokens,
                            reasoning_effort=reasoning_effort,
                            session_id=session_id,
                            attempt=provider_attempt,
                        ),
                        timeout=max(0.05, remaining),
                    )
                except TimeoutError:
                    last_error = ProviderError(
                        "Provider timed out.",
                        provider=adapter.id,
                        kind="timeout",
                        retryable=True,
                        timeout=True,
                    )
                    result = ProviderResult(
                        text="",
                        provider=adapter.id,
                        model=getattr(adapter, "model", "unknown"),
                        attempt=provider_attempt,
                        latency_ms=int((time.monotonic() - started) * 1000),
                        error=last_error.message,
                    )
                except ProviderError as exc:
                    last_error = exc
                    result = ProviderResult(
                        text="",
                        provider=adapter.id,
                        model=getattr(adapter, "model", "unknown"),
                        attempt=provider_attempt,
                        latency_ms=int((time.monotonic() - started) * 1000),
                        error=exc.message,
                    )
                except Exception as exc:  # noqa: BLE001
                    last_error = ProviderError(
                        "Provider failed unexpectedly.",
                        provider=adapter.id,
                        kind="provider_error",
                        retryable=True,
                    )
                    result = ProviderResult(
                        text="",
                        provider=adapter.id,
                        model=getattr(adapter, "model", "unknown"),
                        attempt=provider_attempt,
                        latency_ms=int((time.monotonic() - started) * 1000),
                        error=f"{last_error.message} ({type(exc).__name__})",
                    )

                self._notify(result)
                if result.ok:
                    self.budget.record(result.cost_usd)
                    return RouterOutcome(
                        result=result,
                        fallback_used=(adapter.id != self.settings.vlm_provider),
                        attempts=attempts,
                        errors=errors,
                    )

                errors.append(result.error or "provider error")
                retryable = last_error.retryable if last_error else True
                if not retryable:
                    assert last_error is not None
                    raise last_error
                if is_primary and provider_attempt < max_attempts:
                    continue
                break

        if last_error is not None:
            raise last_error
        raise ProviderError(
            "All configured model providers failed.", provider=self.primary_id, retryable=True
        )
