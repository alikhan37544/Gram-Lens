"""Stage 1 — provider call, schema validation, one repair, raw persistence."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from app.config import Settings
from app.db import database, repo
from app.errors import AppError
from app.prompts.stage1 import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    build_repair_text,
    build_user_text,
    load_stage1_schema,
)
from app.providers.base import ProviderError, ProviderResult
from app.providers.router import ProviderRouter
from app.utils import new_id, utc_now_iso


@dataclass
class Stage1Outcome:
    data: dict[str, Any]
    provider: str
    model: str
    fallback_used: bool
    attempts: int
    cost_usd: float
    allowance_usd: float | None
    latency_ms: int
    usage: dict[str, Any]
    raw_paths: list[str] = field(default_factory=list)
    prompt_version: str = PROMPT_VERSION
    schema_version: str = "1.0"
    ambiguity_notes: list[dict[str, Any]] = field(default_factory=list)


def _schema_error(parsed: dict[str, Any] | None, schema: dict[str, Any]) -> str | None:
    validator = Draft202012Validator(schema)
    if parsed is None:
        return "Response was not a JSON object."
    errors = sorted(validator.iter_errors(parsed), key=lambda err: list(err.absolute_path))
    if not errors:
        return None
    first = errors[0]
    path = ".".join(str(part) for part in first.absolute_path) or "<root>"
    return f"{path}: {first.message}"


def _safe_error_code(exc: ProviderError) -> tuple[str, int, bool, str]:
    if exc.kind == "cost_cap":
        return (
            "rate_limited",
            429,
            True,
            exc.message or "Cost cap reached; switching to local-only mode.",
        )
    if exc.timeout or exc.kind in {"timeout", "deadline"}:
        return ("provider_timeout", 504, True, "The vision model timed out. Please retry.")
    if exc.kind == "provider_auth":
        return (
            "provider_config",
            502,
            False,
            "The vision provider rejected its API key. Check the server configuration.",
        )
    if exc.kind == "provider_bad_request":
        return (
            "provider_config",
            502,
            False,
            "The vision provider rejected the model or schema. Check the server configuration.",
        )
    if exc.kind == "refusal" or (exc.kind == "http_4xx" and not exc.retryable):
        return (
            "provider_error",
            502,
            False,
            "The vision model could not read these photos. Retake without people or glare.",
        )
    return ("provider_error", 502, True, "The vision model failed. Please retry.")


def _raw_file(
    settings: Settings, meal_id: str, provider: str, attempt: int, calls: int
) -> Path:
    folder = settings.data_dir / "eval" / "raw" / meal_id
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{provider}-{attempt}"
    path = folder / f"{base}.json"
    if path.exists():
        path = folder / f"{base}-{calls}.json"
    return path


async def run_stage1(
    settings: Settings,
    *,
    meal_id: str,
    images: list[bytes],
    photo_roles: list[str],
    metadata: dict[str, Any],
    kitchenware: list[dict[str, Any]],
    router: ProviderRouter | None = None,
    session_id: str | None = None,
) -> Stage1Outcome:
    schema = load_stage1_schema()
    user_text = build_user_text(
        note=metadata.get("note"),
        eaten_at=metadata.get("eaten_at"),
        scale_mode=metadata.get("scale_mode") or "auto",
        photo_roles=photo_roles,
        kitchenware=kitchenware,
        manual_weights=metadata.get("manual_weights") or [],
        meal_category=metadata.get("meal_category"),
    )

    raw_paths: list[str] = []
    call_costs: list[float] = []
    call_latencies: list[int] = []
    call_usage: list[dict[str, Any]] = []
    call_count = 0
    fallback_seen = False

    def record(result: ProviderResult) -> None:
        nonlocal call_count, fallback_seen
        call_count += 1
        if result.provider != settings.vlm_provider:
            fallback_seen = True
        if result.cost_usd is not None:
            call_costs.append(float(result.cost_usd))
        call_latencies.append(int(result.latency_ms or 0))
        if result.usage:
            call_usage.append(result.usage)
        raw_path: Path | None = None
        if result.text:
            raw_path = _raw_file(
                settings, meal_id, result.provider, result.attempt, call_count
            )
            raw_path.write_text(
                json.dumps(
                    {
                        "provider": result.provider,
                        "model": result.model,
                        "attempt": result.attempt,
                        "latency_ms": result.latency_ms,
                        "usage": result.usage,
                        "cost_usd": result.cost_usd,
                        "error": result.error,
                        "text": result.text,
                        "parsed": result.parsed,
                        "raw": result.raw,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            raw_paths.append(str(raw_path))
        usage = result.usage or {}
        try:
            with database.transaction(settings) as conn:
                repo.add_llm_call(
                    conn,
                    {
                        "id": new_id("llm"),
                        "meal_id": meal_id,
                        "stage": "stage1",
                        "provider": result.provider,
                        "model": result.model,
                        "attempt": result.attempt,
                        "billing_source": result.billing_source,
                        "prompt_version": PROMPT_VERSION,
                        "input_tokens": usage.get("prompt_tokens"),
                        "cached_tokens": usage.get("cached_tokens"),
                        "output_tokens": usage.get("completion_tokens"),
                        "cost_usd": result.cost_usd,
                        "allowance_usd": result.allowance_usd,
                        "usage": usage,
                        "latency_ms": result.latency_ms,
                        "status": "ok" if result.ok else "error",
                        "error": result.error,
                        "raw_response_path": str(raw_path) if raw_path else None,
                        "created_at": utc_now_iso(),
                    },
                )
        except Exception:  # noqa: BLE001 - logging must not break the pipeline
            pass

    provider_router = router or ProviderRouter(settings, on_call=record)
    if router is not None and provider_router.on_call is None:
        provider_router.on_call = record

    images = images or []
    try:
        outcome = await provider_router.complete_json(
            system=SYSTEM_PROMPT,
            user_text=user_text,
            images=images,
            schema=schema,
            max_tokens=settings.vlm_max_output_tokens,
            reasoning_effort=settings.vlm_reasoning_effort,
            session_id=session_id or meal_id,
        )
    except ProviderError as exc:
        code, status, retryable, message = _safe_error_code(exc)
        raise AppError(code, message, status_code=status, retryable=retryable,
                       provider=exc.provider) from exc

    parsed = outcome.result.parsed
    error = _schema_error(parsed, schema)
    if error is not None:
        repair_text = build_repair_text(user_text, error)
        try:
            repaired = await provider_router.complete_json(
                system=SYSTEM_PROMPT,
                user_text=repair_text,
                images=images,
                schema=schema,
                max_tokens=settings.vlm_max_output_tokens,
                reasoning_effort=settings.vlm_reasoning_effort,
                session_id=session_id or meal_id,
            )
        except ProviderError as exc:
            code, status, retryable, message = _safe_error_code(exc)
            raise AppError(code, message, status_code=status, retryable=retryable,
                           provider=exc.provider) from exc
        fallback_seen = fallback_seen or repaired.fallback_used
        parsed = repaired.result.parsed
        error = _schema_error(parsed, schema)
        if error is not None:
            raise AppError(
                "schema_invalid",
                "The model output did not match the Stage 1 schema after one repair.",
                status_code=422,
                retryable=False,
                provider=repaired.result.provider,
            )
        outcome = repaired

    assert parsed is not None
    return Stage1Outcome(
        data=parsed,
        provider=outcome.result.provider,
        model=outcome.result.model,
        fallback_used=fallback_seen or outcome.fallback_used,
        attempts=call_count,
        cost_usd=round(sum(call_costs), 8),
        allowance_usd=outcome.result.allowance_usd,
        latency_ms=sum(call_latencies),
        usage=outcome.result.usage,
        raw_paths=raw_paths,
        prompt_version=PROMPT_VERSION,
        schema_version=str(parsed.get("schema_version", "1.0")),
        ambiguity_notes=list(parsed.get("ambiguities") or []),
    )
