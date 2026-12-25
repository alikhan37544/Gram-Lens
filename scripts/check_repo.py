#!/usr/bin/env python3
"""Repo-level sanity checks: env parity, JSON contracts, links, obvious secrets.

This is intentionally dependency-light and never prints secret values.
Run: uv run python scripts/check_repo.py
"""

from __future__ import annotations

import json
import re
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILURES: list[str] = []
WARNINGS: list[str] = []

SKIP_DIRS = {
    ".git",
    ".venv",
    "node_modules",
    ".next",
    ".nitro",
    ".gradle",
    ".kotlin",
    "build",
    "Pods",
    "data",
    "evals/gold",
    "secrets",
    ".playwright-mcp",
}


def fail(msg: str) -> None:
    FAILURES.append(msg)


def warn(msg: str) -> None:
    WARNINGS.append(msg)


def env_keys(path: Path) -> set[str]:
    keys: set[str] = set()
    for line in path.read_text().splitlines():
        if line and not line.lstrip().startswith("#") and "=" in line:
            keys.add(line.split("=", 1)[0].strip())
    return keys


def check_env() -> None:
    example = ROOT / ".env.example"
    local = ROOT / ".env"
    if not example.exists():
        fail(".env.example is missing")
        return
    if local.exists():
        mode = stat.S_IMODE(local.stat().st_mode)
        if mode & 0o077:
            fail(f".env mode is {oct(mode)}; expected 600")
        a, b = env_keys(example), env_keys(local)
        if a != b:
            fail(f"env key mismatch: example-only={sorted(a - b)} local-only={sorted(b - a)}")
    else:
        warn(".env not present (fine for CI)")


def check_json() -> None:
    paths = [
        ROOT / "packages/contracts/stage1.schema.json",
        ROOT / "packages/contracts/examples/stage1.example.json",
        ROOT / "evals/gold/manifest.schema.json",
    ]
    for path in paths:
        if not path.exists():
            fail(f"missing JSON contract: {path.relative_to(ROOT)}")
            continue
        try:
            json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            fail(f"invalid JSON {path.relative_to(ROOT)}: {exc}")


def check_stage1_example() -> None:
    schema_path = ROOT / "packages/contracts/stage1.schema.json"
    example_path = ROOT / "packages/contracts/examples/stage1.example.json"
    if not schema_path.exists() or not example_path.exists():
        return
    try:
        import jsonschema
    except ImportError:
        warn("jsonschema not installed; skipped example validation")
        return
    try:
        jsonschema.validate(
            json.loads(example_path.read_text()), json.loads(schema_path.read_text())
        )
    except Exception as exc:  # noqa: BLE001 - report the validation problem
        fail(f"stage1 example does not validate: {exc}")


def check_links() -> None:
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for path in ROOT.rglob("*.md"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        text = path.read_text(errors="ignore")
        for target in link_re.findall(text):
            clean = target.split("#", 1)[0]
            if not clean or clean.startswith(("http://", "https://", "mailto:")):
                continue
            if not (path.parent / clean).resolve().exists():
                fail(f"broken link in {path.relative_to(ROOT)} -> {clean}")
        fences = sum(1 for line in text.splitlines() if line.startswith("```"))
        if fences % 2:
            fail(f"unbalanced code fences in {path.relative_to(ROOT)}")


SECRET_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{24,}\b"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._-]{20,}"),
]

SKIP_FILES = {".env", ".env.example", "pnpm-lock.yaml", "uv.lock", "bun.lock"}


def check_secrets() -> None:
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in SKIP_DIRS for part in rel.parts) or str(rel) in SKIP_FILES:
            continue
        if path.suffix in {".png", ".jpg", ".jpeg", ".webp", ".ico", ".pdf", ".db"}:
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(text):
                fail(f"possible secret in {rel}")
                break


def check_visual_samples() -> None:
    """Validate the private, owner-provided visual sample set when present."""
    manifest_path = ROOT / "data/private/visual_samples/manifest.json"
    if not manifest_path.exists():
        return
    try:
        data = json.loads(manifest_path.read_text())
    except json.JSONDecodeError as exc:
        fail(f"visual sample manifest is invalid JSON: {exc}")
        return
    meals = data.get("meals")
    if not isinstance(meals, list) or not meals:
        fail("visual sample manifest has no meals")
        return

    seen_ids: set[str] = set()
    seen_hashes: set[str] = set()
    seen_files: set[str] = set()
    evaluable = 0
    for meal in meals:
        mid = meal.get("meal_id")
        if not mid or mid in seen_ids:
            fail(f"visual sample duplicate/missing meal_id: {mid!r}")
        seen_ids.add(mid)
        if not isinstance(meal.get("calorie_evaluable"), bool):
            fail(f"{mid}: calorie_evaluable must be boolean")
        elif meal["calorie_evaluable"]:
            evaluable += 1
        images = meal.get("images") or []
        if not images:
            fail(f"{mid}: no images")
        primaries = [im for im in images if im.get("role") == "primary"]
        if len(primaries) != 1:
            fail(f"{mid}: expected exactly one primary image, got {len(primaries)}")
        for im in images:
            rel = im.get("curated_file", "")
            path = ROOT / rel
            if not path.exists():
                fail(f"{mid}: missing curated image {rel}")
                continue
            digest = im.get("sha256")
            if digest in seen_hashes:
                fail(f"{mid}: duplicate image hash {digest}")
            seen_hashes.add(digest)
            if rel in seen_files:
                fail(f"{mid}: image reused across meals: {rel}")
            seen_files.add(rel)
            if im.get("width", 0) > 1024 or im.get("height", 0) > 1024:
                fail(f"{mid}: curated image exceeds 1024px: {rel}")
            try:
                from PIL import Image

                with Image.open(path) as handle:
                    exif = handle.getexif()
                    gps = exif.get_ifd(34853) if hasattr(exif, "get_ifd") else {}
                    if gps:
                        fail(f"{mid}: GPS EXIF remains in {rel}")
                    if max(handle.size) > 1024:
                        fail(f"{mid}: image on disk exceeds 1024px: {rel}")
            except Exception as exc:  # noqa: BLE001
                fail(f"{mid}: cannot open {rel}: {exc}")

    if evaluable == 0:
        fail("visual sample manifest has no calorie-evaluable meals")
    print(f"visual samples: {len(meals)} meals, {evaluable} calorie-evaluable")


def main() -> int:
    check_env()
    check_json()
    check_stage1_example()
    check_links()
    check_secrets()
    check_visual_samples()

    for warning in WARNINGS:
        print(f"WARN  {warning}")
    for failure in FAILURES:
        print(f"FAIL  {failure}")
    if FAILURES:
        print(f"\n{len(FAILURES)} check(s) failed")
        return 1
    print("repo checks OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
