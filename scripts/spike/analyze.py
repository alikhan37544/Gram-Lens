#!/usr/bin/env python3
"""Throwaway Stage 1 spike: images + note -> perception JSON + cost."""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.config import get_settings  # noqa: E402
from app.prompts.stage1 import SYSTEM_PROMPT, build_user_text, load_stage1_schema  # noqa: E402
from app.providers.router import ProviderRouter  # noqa: E402
from jsonschema import Draft202012Validator  # noqa: E402


def load_image(path: Path, max_edge: int) -> bytes:
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened)
        if image.mode != "RGB":
            image = image.convert("RGB")
        width, height = image.size
        if max(width, height) > max_edge:
            scale = max_edge / float(max(width, height))
            image = image.resize(
                (max(1, int(width * scale)), max(1, int(height * scale))), Image.LANCZOS
            )
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=85)
        return buffer.getvalue()


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    images = [load_image(path, settings.image_max_edge) for path in args.images]
    roles = args.roles or ["top_down" if index == 0 else "other" for index in range(len(images))]
    if len(roles) != len(images):
        roles = ["top_down" if index == 0 else "other" for index in range(len(images))]
    metadata = {
        "note": args.note,
        "eaten_at": None,
        "scale_mode": "auto",
        "manual_weights": [],
    }
    router = ProviderRouter(settings)
    try:
        outcome = await router.complete_json(
            system=SYSTEM_PROMPT,
            user_text=build_user_text(
                note=args.note,
                eaten_at=None,
                scale_mode="auto",
                photo_roles=roles,
                kitchenware=args.kitchenware,
                manual_weights=metadata["manual_weights"],
            ),
            images=images,
            schema=load_stage1_schema(),
            max_tokens=settings.vlm_max_output_tokens,
            reasoning_effort=settings.vlm_reasoning_effort,
            session_id=f"spike-{args.note or 'meal'}",
        )
    except Exception as exc:  # noqa: BLE001
        print(f"provider failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    result = outcome.result
    parsed = result.parsed
    if parsed is None:
        print("model did not return a JSON object", file=sys.stderr)
        print(result.text, file=sys.stderr)
        return 1
    errors = sorted(
        Draft202012Validator(load_stage1_schema()).iter_errors(parsed),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        print(f"schema invalid: {errors[0].message}", file=sys.stderr)
    print(json.dumps(parsed, ensure_ascii=False, indent=2))
    usage = result.usage or {}
    print(
        f"provider={result.provider} model={result.model} attempt={result.attempt} "
        f"latency_ms={result.latency_ms} prompt_tokens={usage.get('prompt_tokens')} "
        f"cached_tokens={usage.get('cached_tokens')} "
        f"completion_tokens={usage.get('completion_tokens')} "
        f"cost_usd={result.cost_usd} fallback={outcome.fallback_used}",
        file=sys.stderr,
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="GramLens Stage 1 perception spike")
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--note", default=None)
    parser.add_argument(
        "--roles",
        nargs="+",
        choices=["top_down", "angle_45", "scale", "label", "leftover", "other"],
        default=None,
    )
    parser.add_argument("--kitchenware", action="store_true", help="include standard presets")
    args = parser.parse_args()
    args.kitchenware = (
        [
            {
                "id": "katori_steel_150",
                "label": "Steel katori (150 ml)",
                "type": "bowl",
                "volume_ml": 150.0,
                "fill_fraction": 0.8,
                "tare_weight_g": 55.0,
            }
        ]
        if args.kitchenware
        else []
    )
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
