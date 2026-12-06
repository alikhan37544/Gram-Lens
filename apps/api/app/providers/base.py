"""Provider protocol and result/error types."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ProviderResult:
    text: str
    provider: str
    model: str
    attempt: int = 1
    latency_ms: int = 0
    parsed: dict[str, Any] | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    cost_usd: float | None = None
    allowance_usd: float | None = None
    billing_source: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


# The ENV contract names this LLMResult; keep a compatible alias.
LLMResult = ProviderResult


class ProviderError(Exception):
    """Transport/provider failure with a safe, non-secret message."""

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        kind: str = "provider_error",
        status_code: int | None = None,
        retryable: bool = True,
        timeout: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.kind = kind
        self.status_code = status_code
        self.retryable = retryable
        self.timeout = timeout

    @property
    def code(self) -> str:
        if self.timeout or self.kind == "timeout":
            return "provider_timeout"
        return "provider_error"


class VLMProvider(Protocol):
    id: str
    model: str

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
    ) -> ProviderResult: ...
