"""DeepInfra primary adapter (pricing + service tier + prompt cache key)."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.providers.openai_compatible import OpenAICompatibleProvider


class DeepInfraProvider(OpenAICompatibleProvider):
    id = "deepinfra"

    def __init__(self, settings: Settings) -> None:
        key = settings.deepinfra_api_key
        super().__init__(
            provider_id="deepinfra",
            model=settings.deepinfra_model,
            base_url=settings.deepinfra_base_url,
            api_key=key.get_secret_value() if key else "",
            timeout_seconds=settings.deepinfra_timeout_seconds,
            temperature=settings.vlm_temperature,
        )
        self._input_price = settings.deepinfra_price_input_per_m
        self._output_price = settings.deepinfra_price_output_per_m
        self._cached_price = settings.deepinfra_price_cached_per_m
        self._service_tier = settings.deepinfra_service_tier
        self._prompt_cache_key = settings.deepinfra_prompt_cache_key

    def _extra_payload(self) -> dict[str, Any]:
        return {
            "service_tier": self._service_tier,
            "prompt_cache_key": self._prompt_cache_key,
        }

    def _cost(self, usage: dict[str, Any]) -> float | None:
        try:
            prompt = float(usage.get("prompt_tokens") or 0)
            cached = float(usage.get("cached_tokens") or 0)
            output = float(usage.get("completion_tokens") or 0)
        except (TypeError, ValueError):
            return None
        cached = min(cached, prompt)
        uncached = prompt - cached
        cost = (
            uncached * self._input_price
            + cached * self._cached_price
            + output * self._output_price
        ) / 1_000_000
        return round(cost, 8)
