"""MiMo Token Plan fallback adapter."""

from __future__ import annotations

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
