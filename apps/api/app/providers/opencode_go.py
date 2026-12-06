"""OpenCode Go fallback adapter — DeepSeek model only."""

from __future__ import annotations

from typing import Any

from app.config import OPENCODE_GO_MODEL, Settings
from app.providers.openai_compatible import OpenAICompatibleProvider


class OpenCodeGoProvider(OpenAICompatibleProvider):
    id = "opencode_go"

    def __init__(self, settings: Settings) -> None:
        if settings.opencode_go_model != OPENCODE_GO_MODEL:
            raise ValueError(f"OpenCode Go may only use {OPENCODE_GO_MODEL}")
        key = settings.opencode_go_api_key
        super().__init__(
            provider_id="opencode_go",
            model=settings.opencode_go_model,
            base_url=settings.opencode_go_base_url,
            api_key=key.get_secret_value() if key else "",
            timeout_seconds=settings.opencode_go_timeout_seconds,
            temperature=settings.vlm_temperature,
        )
        self._user_agent = settings.opencode_go_user_agent

    def _headers(self, session_id: str | None) -> dict[str, str]:
        headers = super()._headers(session_id)
        headers["x-opencode-session"] = session_id or "gramlens-session"
        headers["User-Agent"] = self._user_agent
        return headers

    def _extract_billing(
        self, usage: dict[str, Any]
    ) -> tuple[float | None, str | None]:
        opencode = usage.get("opencode")
        if not isinstance(opencode, dict):
            return None, None
        allowance = opencode.get("allowance")
        try:
            allowance_value = float(allowance) if allowance is not None else None
        except (TypeError, ValueError):
            allowance_value = None
        billing = opencode.get("billing_source")
        return allowance_value, str(billing) if billing is not None else None
