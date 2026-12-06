"""MiMo Token Plan fallback adapter."""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.providers.openai_compatible import OpenAICompatibleProvider


class MiMoProvider(OpenAICompatibleProvider):
    id = "mimo"

    def __init__(self, settings: Settings) -> None:
        key = settings.mimo_api_key
        super().__init__(
            provider_id="mimo",
            model=settings.mimo_model,
            base_url=settings.mimo_base_url,
            api_key=key.get_secret_value() if key else "",
            timeout_seconds=settings.mimo_timeout_seconds,
            temperature=settings.vlm_temperature,
        )
        self._input_price = settings.mimo_price_input_per_m
        self._output_price = settings.mimo_price_output_per_m

    def _cost(self, usage: dict[str, Any]) -> float | None:
        """Conservative USD-equivalent for cost caps; Token Plan bills credits."""
        try:
            prompt = float(usage.get("prompt_tokens") or 0)
            output = float(usage.get("completion_tokens") or 0)
        except (TypeError, ValueError):
            return None
        return round(
            (prompt * self._input_price + output * self._output_price) / 1_000_000,
            8,
        )
