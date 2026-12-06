"""One OpenAI-compatible Chat Completions transport for all providers."""

from __future__ import annotations

import base64
import json
import time
from typing import Any

import httpx

from app.providers.base import ProviderError, ProviderResult


class OpenAICompatibleProvider:
    """Shared transport. Subclasses only own headers/model quirks/pricing."""

    id = "openai_compatible"

    def __init__(
        self,
        *,
        provider_id: str,
        model: str,
        base_url: str,
        api_key: str,
        timeout_seconds: float,
        temperature: float,
    ) -> None:
        self.id = provider_id
        self.model = model
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature

    def _headers(self, session_id: str | None) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def _extra_payload(self) -> dict[str, Any]:
        return {}

    def _extract_billing(
        self, usage: dict[str, Any]
    ) -> tuple[float | None, str | None]:
        return None, None

    def _cost(self, usage: dict[str, Any]) -> float | None:
        return None

    @staticmethod
    def _data_url(image: bytes) -> str:
        encoded = base64.b64encode(image).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"

    @staticmethod
    def _usage(data: dict[str, Any]) -> dict[str, Any]:
        usage = data.get("usage") or {}
        if not isinstance(usage, dict):
            return {}
        details = usage.get("prompt_tokens_details") or {}
        cached = details.get("cached_tokens") if isinstance(details, dict) else None
        return {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "cached_tokens": cached if cached is not None else usage.get("cached_tokens", 0),
            "image_tokens": details.get("image_tokens") if isinstance(details, dict) else None,
            "opencode": usage.get("opencode"),
        }

    @staticmethod
    def _content(data: dict[str, Any]) -> str:
        try:
            message = data["choices"][0]["message"]
            content = message["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                "Provider response did not contain a message.",
                kind="invalid_response",
            ) from exc
        if isinstance(content, list):
            parts = [part.get("text", "") for part in content if isinstance(part, dict)]
            return "".join(parts)
        if content is None:
            raise ProviderError("Provider returned empty content.", kind="invalid_response")
        return str(content)

    @staticmethod
    def _parse_json(text: str) -> dict[str, Any] | None:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:]
        try:
            value = json.loads(cleaned)
        except (TypeError, ValueError):
            return None
        return value if isinstance(value, dict) else None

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
        content: list[dict[str, Any]] = [{"type": "text", "text": user_text}]
        for image in images:
            # Deliberately no `detail` parameter: DeepInfra does not support it.
            content.append({"type": "image_url", "image_url": {"url": self._data_url(image)}})

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "reasoning_effort": reasoning_effort or "none",
            "max_tokens": max_tokens,
            "temperature": self.temperature,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "stage1_perception",
                    "strict": True,
                    "schema": schema,
                },
            },
            **self._extra_payload(),
        }

        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(session_id),
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "Provider timed out.",
                provider=self.id,
                kind="timeout",
                retryable=True,
                timeout=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "Provider connection failed.",
                provider=self.id,
                kind="connection",
                retryable=True,
            ) from exc

        latency_ms = int((time.monotonic() - started) * 1000)
        if response.status_code == 429:
            raise ProviderError(
                "Provider rate limited the request.",
                provider=self.id,
                kind="rate_limited",
                status_code=429,
                retryable=True,
            )
        if response.status_code >= 500:
            raise ProviderError(
                f"Provider returned HTTP {response.status_code}.",
                provider=self.id,
                kind="http_5xx",
                status_code=response.status_code,
                retryable=True,
            )
        if response.status_code in {401, 403}:
            raise ProviderError(
                f"Provider authentication failed (HTTP {response.status_code}).",
                provider=self.id,
                kind="provider_auth",
                status_code=response.status_code,
                retryable=False,
            )
        if response.status_code == 400:
            raise ProviderError(
                "Provider rejected the model, schema, or parameters.",
                provider=self.id,
                kind="provider_bad_request",
                status_code=response.status_code,
                retryable=False,
            )
        if response.status_code >= 400:
            raise ProviderError(
                f"Provider rejected the request (HTTP {response.status_code}).",
                provider=self.id,
                kind="http_4xx",
                status_code=response.status_code,
                retryable=False,
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError(
                "Provider returned non-JSON HTTP content.",
                provider=self.id,
                kind="invalid_response",
                retryable=True,
            ) from exc
        if not isinstance(data, dict):
            raise ProviderError(
                "Provider returned an unexpected response shape.",
                provider=self.id,
                kind="invalid_response",
                retryable=True,
            )

        text = self._content(data)
        usage = self._usage(data)
        cost = self._cost(usage)
        allowance, billing = self._extract_billing(usage)
        finish_reason = None
        try:
            finish_reason = data["choices"][0].get("finish_reason")
        except (KeyError, IndexError, TypeError):
            pass
        return ProviderResult(
            text=text,
            parsed=self._parse_json(text),
            provider=self.id,
            model=self.model,
            attempt=attempt,
            latency_ms=latency_ms,
            usage={**usage, "finish_reason": finish_reason},
            cost_usd=cost,
            allowance_usd=allowance,
            billing_source=billing,
            raw=data,
        )
