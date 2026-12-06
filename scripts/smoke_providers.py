#!/usr/bin/env python3
"""Explicit provider smoke test. Makes tiny paid calls only when invoked.

Never prints API keys. Prints model presence, tokens, cost/allowance, latency.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import sys
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.config import (  # noqa: E402
    DEEPINFRA_MODEL,
    MIMO_MODEL,
    OPENCODE_GO_MODEL,
    Settings,
    get_settings,
)
from app.providers.deepinfra import DeepInfraProvider  # noqa: E402
from app.providers.mimo import MiMoProvider  # noqa: E402
from app.providers.opencode_go import OpenCodeGoProvider  # noqa: E402

SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ok", "description"],
    "properties": {
        "ok": {"type": "boolean"},
        "description": {"type": "string"},
    },
}


def tiny_jpeg() -> bytes:
    image = Image.new("RGB", (96, 64), (235, 220, 200))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=70)
    return buffer.getvalue()


def key_for(settings: Settings, name: str) -> str:
    value = {
        "deepinfra": settings.deepinfra_api_key,
        "mimo": settings.mimo_api_key,
        "opencode_go": settings.opencode_go_api_key,
    }[name]
    return value.get_secret_value() if value else ""


def adapter_for(settings: Settings, name: str):
    return {
        "deepinfra": DeepInfraProvider,
        "mimo": MiMoProvider,
        "opencode_go": OpenCodeGoProvider,
    }[name](settings)


def model_for(settings: Settings, name: str) -> str:
    return {
        "deepinfra": DEEPINFRA_MODEL,
        "mimo": MIMO_MODEL,
        "opencode_go": OPENCODE_GO_MODEL,
    }[name]


async def list_models(settings: Settings, name: str) -> tuple[bool | None, str | None]:
    key = key_for(settings, name)
    if not key:
        return None, "no key"
    base_url = {
        "deepinfra": settings.deepinfra_base_url,
        "mimo": settings.mimo_base_url,
        "opencode_go": settings.opencode_go_base_url,
    }[name]
    models_url = base_url.replace("/v1/openai", "/v1/openai/models")
    if name == "opencode_go":
        models_url = "https://opencode.ai/inference/go/v1/models"
    elif not models_url.endswith("/models"):
        models_url = f"{base_url.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {key}"}
    if name == "opencode_go":
        headers["User-Agent"] = settings.opencode_go_user_agent
        headers["x-opencode-session"] = "gramlens-smoke"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(models_url, headers=headers)
        if response.status_code >= 400:
            return False, f"HTTP {response.status_code}"
        data = response.json()
        ids = [item.get("id") for item in data.get("data", []) if isinstance(item, dict)]
        wanted = model_for(settings, name)
        return wanted in ids, None if wanted in ids else f"{wanted} not listed"
    except (httpx.HTTPError, ValueError) as exc:
        return False, type(exc).__name__


async def smoke(settings: Settings, name: str) -> None:
    if not key_for(settings, name):
        print(f"{name}: skipped (no key configured)")
        return
    present, list_error = await list_models(settings, name)
    print(f"{name}: model_listed={present} model={model_for(settings, name)}")
    if list_error:
        print(f"{name}: model-list note: {list_error}")
    adapter = adapter_for(settings, name)
    try:
        result = await adapter.complete_json(
            system="You are a connectivity smoke test. Return JSON only.",
            user_text='Return {"ok": true, "description": "tiny color image"} as JSON.',
            images=[tiny_jpeg()],
            schema=SCHEMA,
            max_tokens=128,
            reasoning_effort="none",
            session_id="gramlens-smoke",
            attempt=1,
        )
    except Exception as exc:  # noqa: BLE001 - never print secrets
        print(f"{name}: request failed ({type(exc).__name__}: {exc})")
        return
    usage = result.usage or {}
    print(
        f"{name}: ok={result.ok} latency_ms={result.latency_ms} "
        f"prompt_tokens={usage.get('prompt_tokens')} "
        f"cached_tokens={usage.get('cached_tokens')} "
        f"completion_tokens={usage.get('completion_tokens')} "
        f"cost_usd={result.cost_usd} allowance_usd={result.allowance_usd} "
        f"billing={result.billing_source}"
    )
    if result.error:
        print(f"{name}: error={result.error}")
    parsed = result.parsed
    print(f"{name}: parsed_ok={bool(parsed)}")


async def main_async(selection: str) -> int:
    settings = get_settings()
    names = {
        "primary": [settings.vlm_provider],
        "chain": [settings.vlm_provider, *settings.fallback_providers],
        "all": ["deepinfra", "mimo", "opencode_go"],
        "deepinfra": ["deepinfra"],
        "mimo": ["mimo"],
        "opencode_go": ["opencode_go"],
    }[selection]
    for name in dict.fromkeys(names):
        if name == "mock":
            print("mock: no network call")
            continue
        await smoke(settings, name)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Tiny opt-in provider smoke test")
    parser.add_argument(
        "--provider",
        choices=["primary", "chain", "all", "deepinfra", "mimo", "opencode_go"],
        default="chain",
    )
    args = parser.parse_args()
    return asyncio.run(main_async(args.provider))


if __name__ == "__main__":
    raise SystemExit(main())
