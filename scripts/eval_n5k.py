#!/usr/bin/env python3
"""Nutrition5k end-to-end benchmark for a local GramLens API.

This is intentionally a *local* harness: it logs in with the app password,
uploads one overhead RGB photo per dish, polls the analysis job, and records
the review draft. It never prints secrets. Run it against a throwaway data dir
so benchmark drafts do not pollute the personal database.

Ground truth is the Nutrition5k dish metadata (USDA-lineage), so results are
"error against Nutrition5k labels", not independent or Indian accuracy.

Examples
--------
    uv run python scripts/eval_n5k.py --self-test
    uv run python scripts/eval_n5k.py \
        --base-url http://127.0.0.1:8000 \
        --images-dir /tmp/opencode/n5k100/overhead \
        --metadata /tmp/opencode/n5k/dish_metadata_cafe1.csv \
        --ids /tmp/opencode/n5k/depth_test_ids.txt \
        --limit 100 --out /tmp/opencode/n5k100_results.json
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import statistics
import sys
import time
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_METADATA = ROOT / "data" / "benchmarks" / "nutrition5k" / "dish_metadata_cafe1.csv"
DEFAULT_IDS = ROOT / "data" / "benchmarks" / "nutrition5k" / "depth_test_ids.txt"
DEFAULT_IMAGES = ROOT / "data" / "benchmarks" / "nutrition5k" / "overhead"
DEFAULT_NUTRITION_DB = ROOT / "data" / "nutrition.db"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _password(env_file: Path) -> str:
    import os

    value = os.environ.get("APP_PASSWORD") or _read_env(env_file).get("APP_PASSWORD", "")
    if not value:
        raise SystemExit("APP_PASSWORD is not set in the environment or env file")
    return value


def _sha256(path: Path) -> str | None:
    if not path.exists():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _db_manifest(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    import sqlite3

    with sqlite3.connect(path) as conn:
        row = conn.execute(
            "select version, built_at, counts_json, sha256 from manifest where id = 1"
        ).fetchone()
    if row is None:
        return None
    return {
        "version": row[0],
        "built_at": row[1],
        "counts": json.loads(row[2]) if row[2] else {},
        "sha256": row[3],
    }


def load_ground_truth(
    metadata_path: Path,
    ids_path: Path,
    *,
    limit: int | None = None,
    offset: int = 0,
) -> list[dict[str, Any]]:
    ids = [
        line.strip()
        for line in ids_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ids = ids[offset:]
    if limit is not None:
        ids = ids[:limit]
    wanted = set(ids)
    metadata: dict[str, dict[str, Any]] = {}
    with metadata_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if not row or row[0] not in wanted:
                continue
            ingredients = []
            for index in range(6, len(row) - 6, 7):
                try:
                    ingredients.append(
                        {
                            "name": row[index + 1].strip(),
                            "grams": float(row[index + 2]),
                            "kcal": float(row[index + 3]),
                            "fat_g": float(row[index + 4]),
                            "carb_g": float(row[index + 5]),
                            "protein_g": float(row[index + 6]),
                        }
                    )
                except (ValueError, IndexError):
                    continue
            metadata[row[0]] = {
                "dish": row[0],
                "gt_kcal": float(row[1]),
                "gt_mass": float(row[2]),
                "gt_fat": float(row[3]),
                "gt_carb": float(row[4]),
                "gt_protein": float(row[5]),
                "ingredients": ingredients,
                "n_ingredients": len(ingredients),
            }
    rows = []
    for dish_id in ids:
        if dish_id not in metadata:
            continue
        item = metadata[dish_id]
        ingredient_mass = sum(ingredient["grams"] for ingredient in item["ingredients"])
        mass_gap = abs(ingredient_mass - item["gt_mass"])
        item["ingredient_mass"] = round(ingredient_mass, 2)
        item["clean"] = not (
            item["gt_kcal"] > 3000
            or item["gt_mass"] > 2000
            or mass_gap > max(1.0, 0.01 * item["gt_mass"])
        )
        if item["gt_kcal"] > 3000:
            item["exclude_reason"] = "kcal>3000"
        elif item["gt_mass"] > 2000:
            item["exclude_reason"] = "mass>2000g"
        elif mass_gap > max(1.0, 0.01 * item["gt_mass"]):
            item["exclude_reason"] = "ingredient-mass-mismatch"
        else:
            item["exclude_reason"] = None
        rows.append(item)
    return rows


def pct_error(predicted: float | None, truth: float | None) -> float | None:
    if predicted is None or truth is None or truth == 0:
        return None
    return abs(float(predicted) - float(truth)) / abs(float(truth)) * 100.0


def _mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def _median(values: list[float]) -> float:
    return statistics.median(values) if values else 0.0


def bootstrap_ci(
    values: list[float], *, resamples: int = 1000, seed: int = 42
) -> list[float] | None:
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    stats = []
    for _ in range(resamples):
        sample = [values[rng.randrange(len(values))] for _ in values]
        stats.append(statistics.fmean(sample))
    stats.sort()
    low = stats[max(0, int(0.025 * resamples) - 1)]
    high = stats[min(resamples - 1, int(0.975 * resamples))]
    return [round(low, 2), round(high, 2)]


def compute_row(
    truth: dict[str, Any],
    meal: dict[str, Any],
    job: dict[str, Any],
    *,
    wall_ms: int,
) -> dict[str, Any]:
    totals = meal.get("totals") or {}
    totals_range = meal.get("totals_range") or {}
    kcal_range = totals_range.get("kcal") if isinstance(totals_range, dict) else None
    items = meal.get("items") or []
    predicted_mass = sum(float(item.get("grams") or 0) for item in items)
    unresolved = sum(1 for item in items if str(item.get("source") or "none") == "none")
    pred_kcal = float(totals.get("kcal") or 0)
    return {
        "dish": truth["dish"],
        "title": meal.get("title"),
        "status": meal.get("status"),
        "provider": meal.get("provider"),
        "model": meal.get("model"),
        "fallback_used": meal.get("fallback_used"),
        "attempt": int(job.get("attempt") or 0),
        "gt_kcal": truth["gt_kcal"],
        "pred_kcal": pred_kcal,
        "ape": pct_error(pred_kcal, truth["gt_kcal"]),
        "error_kcal": round(pred_kcal - truth["gt_kcal"], 1),
        "gt_mass": truth["gt_mass"],
        "pred_mass": round(predicted_mass, 1),
        "mass_ape": pct_error(predicted_mass, truth["gt_mass"]),
        "gt_fat": truth["gt_fat"],
        "pred_fat": float(totals.get("fat_g") or 0),
        "fat_ape": pct_error(float(totals.get("fat_g") or 0), truth["gt_fat"]),
        "gt_carb": truth["gt_carb"],
        "pred_carb": float(totals.get("carb_g") or 0),
        "carb_ape": pct_error(float(totals.get("carb_g") or 0), truth["gt_carb"]),
        "gt_protein": truth["gt_protein"],
        "pred_protein": float(totals.get("protein_g") or 0),
        "protein_ape": pct_error(float(totals.get("protein_g") or 0), truth["gt_protein"]),
        "range": kcal_range,
        "range_covered": bool(
            isinstance(kcal_range, list)
            and len(kcal_range) == 2
            and float(kcal_range[0]) <= truth["gt_kcal"] <= float(kcal_range[1])
        ),
        "n_ingredients": truth["n_ingredients"],
        "ingredients": [ingredient["name"] for ingredient in truth["ingredients"]],
        "item_count": len(items),
        "unresolved": unresolved,
        "items": [
            {
                "name": item.get("name"),
                "grams": item.get("grams"),
                "kcal": item.get("kcal"),
                "source": item.get("source"),
                "confidence": item.get("confidence"),
                "flags": item.get("flags"),
            }
            for item in items
        ],
        "warnings": meal.get("warnings") or [],
        "ambiguities": meal.get("ambiguities") or [],
        "cost_usd": float(meal.get("cost_usd") or 0),
        "provider_latency_ms": meal.get("latency_ms"),
        "wall_ms": wall_ms,
        "clean": truth["clean"],
        "exclude_reason": truth["exclude_reason"],
        "error": job.get("error"),
    }


def _summarize_subset(rows: list[dict[str, Any]]) -> dict[str, Any]:
    apes = [row["ape"] for row in rows if row.get("ape") is not None]
    mass_apes = [row["mass_ape"] for row in rows if row.get("mass_ape") is not None]
    errors = [row["error_kcal"] for row in rows if row.get("error_kcal") is not None]
    return {
        "n": len(rows),
        "calorie_mape": round(_mean(apes), 2) if apes else None,
        "calorie_mdape": round(_median(apes), 2) if apes else None,
        "calorie_mae": round(_mean([abs(error) for error in errors]), 2) if errors else None,
        "calorie_bias": round(_mean(errors), 2) if errors else None,
        "mass_mape": round(_mean(mass_apes), 2) if mass_apes else None,
        "range_coverage": (
            round(sum(1 for row in rows if row["range_covered"]) / len(rows), 3)
            if rows
            else None
        ),
        "within_10": round(sum(1 for ape in apes if ape <= 10) / len(apes), 3) if apes else None,
        "within_20": round(sum(1 for ape in apes if ape <= 20) / len(apes), 3) if apes else None,
        "within_25": round(sum(1 for ape in apes if ape <= 25) / len(apes), 3) if apes else None,
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    clean = [row for row in rows if row["clean"] and row.get("error") is None]
    apes = [row["ape"] for row in clean if row.get("ape") is not None]
    errors = [abs(row["error_kcal"]) for row in clean if row.get("error_kcal") is not None]
    total_items = sum(row["item_count"] for row in clean)
    unresolved = sum(row["unresolved"] for row in clean)
    costs = [row["cost_usd"] for row in clean]
    wall = [row["wall_ms"] for row in clean]
    provider_latency = [
        row["provider_latency_ms"] for row in clean if row["provider_latency_ms"] is not None
    ]
    macro_mae = {}
    for key in ("fat", "carb", "protein"):
        values = [
            abs(row[f"pred_{key}"] - row[f"gt_{key}"]) for row in clean
        ]
        macro_mae[key] = round(_mean(values), 2) if values else None

    by_ingredients = {}
    for label, predicate in (
        ("1", lambda row: row["n_ingredients"] == 1),
        ("2-4", lambda row: 2 <= row["n_ingredients"] <= 4),
        ("5+", lambda row: row["n_ingredients"] >= 5),
    ):
        by_ingredients[label] = _summarize_subset([row for row in clean if predicate(row)])
    by_kcal = {}
    for label, predicate in (
        ("<200", lambda row: row["gt_kcal"] < 200),
        ("200-400", lambda row: 200 <= row["gt_kcal"] <= 400),
        (">400", lambda row: row["gt_kcal"] > 400),
    ):
        by_kcal[label] = _summarize_subset([row for row in clean if predicate(row)])

    return {
        "n_total": len(rows),
        "n_clean": len(clean),
        "n_excluded": sum(1 for row in rows if not row["clean"]),
        "n_failed": sum(1 for row in rows if row.get("error") not in (None, "")),
        "calorie_mape": round(_mean(apes), 2) if apes else None,
        "calorie_mape_ci95": bootstrap_ci(apes),
        "calorie_mdape": round(_median(apes), 2) if apes else None,
        "calorie_mae": round(_mean(errors), 2) if errors else None,
        "calorie_mae_ci95": bootstrap_ci(errors),
        "calorie_bias": round(
            _mean([row["error_kcal"] for row in clean if row.get("error_kcal") is not None]),
            2,
        ),
        "within_10": round(sum(1 for ape in apes if ape <= 10) / len(apes), 3) if apes else None,
        "within_20": round(sum(1 for ape in apes if ape <= 20) / len(apes), 3) if apes else None,
        "within_25": round(sum(1 for ape in apes if ape <= 25) / len(apes), 3) if apes else None,
        "range_coverage": (
            round(sum(1 for row in clean if row["range_covered"]) / len(clean), 3)
            if clean
            else None
        ),
        "mass_mape": round(
            _mean([row["mass_ape"] for row in clean if row["mass_ape"] is not None]), 2
        )
        if clean
        else None,
        "macro_mae_g": macro_mae,
        "total_items": total_items,
        "unresolved_items": unresolved,
        "unresolved_rate": round(unresolved / total_items, 3) if total_items else None,
        "cost_total_usd": round(sum(costs), 6),
        "cost_mean_usd": round(_mean(costs), 8) if costs else None,
        "wall_p50_ms": round(_median(wall), 1) if wall else None,
        "wall_p95_ms": round(sorted(wall)[max(0, int(0.95 * len(wall)) - 1)], 1) if wall else None,
        "provider_latency_p50_ms": round(_median(provider_latency), 1)
        if provider_latency
        else None,
        "attempts_gt1": sum(1 for row in clean if row["attempt"] > 1),
        "providers": dict(Counter(row["provider"] for row in clean if row["provider"])),
        "models": dict(Counter(row["model"] for row in clean if row["model"])),
        "by_ingredients": by_ingredients,
        "by_kcal": by_kcal,
    }


def _print_summary(summary: dict[str, Any]) -> None:
    print("Nutrition5k end-to-end benchmark")
    print(
        f"  dishes: {summary['n_clean']} clean / {summary['n_total']} total "
        f"({summary['n_excluded']} excluded, {summary['n_failed']} failed)"
    )
    print(
        f"  calorie MAPE: {summary['calorie_mape']}% "
        f"(95% CI {summary['calorie_mape_ci95']}), MdAPE {summary['calorie_mdape']}%"
    )
    print(
        f"  calorie MAE: {summary['calorie_mae']} kcal "
        f"(95% CI {summary['calorie_mae_ci95']}), bias {summary['calorie_bias']} kcal"
    )
    print(
        f"  within +/-10/20/25%: {summary['within_10']}/{summary['within_20']}/"
        f"{summary['within_25']}; range coverage {summary['range_coverage']}"
    )
    print(
        f"  mass MAPE: {summary['mass_mape']}%; macro MAE g: {summary['macro_mae_g']}"
    )
    print(
        f"  unresolved: {summary['unresolved_items']}/{summary['total_items']} "
        f"({summary['unresolved_rate']}); attempts>1: {summary['attempts_gt1']}"
    )
    print(
        f"  cost: ${summary['cost_total_usd']} total, "
        f"${summary['cost_mean_usd']}/meal; wall p50/p95 "
        f"{summary['wall_p50_ms']}/{summary['wall_p95_ms']} ms"
    )
    print(f"  providers: {summary['providers']} models: {summary['models']}")


def _login(client: httpx.Client, password: str) -> str:
    csrf = client.get("/api/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/auth/login",
        json={"password": password},
        headers={"X-CSRF-Token": csrf},
    )
    if response.status_code != 200:
        raise SystemExit(f"login failed: HTTP {response.status_code} {response.text[:200]}")
    return client.get("/api/auth/me").json()["csrf_token"]


def _analyze_one(
    client: httpx.Client,
    csrf: str,
    truth: dict[str, Any],
    images: list[tuple[Path, str]],
    *,
    timeout_s: float,
) -> tuple[dict[str, Any], dict[str, Any], int]:
    """Upload 1..n images with their evidence roles (ADR-008)."""

    if not images:
        raise ValueError("at least one image is required")
    for path, _role in images:
        if not path.exists():
            raise FileNotFoundError(path)
    metadata = {
        "note": "",
        "eaten_at": "2026-12-06T13:00:00+05:30",
        "photos": [
            {"photo_id": f"p{index + 1}", "role": role}
            for index, (_path, role) in enumerate(images)
        ],
        "scale_mode": "none",
        "idempotency_key": f"n5k-{truth['dish']}-{uuid.uuid4().hex}",
    }
    started = time.perf_counter()
    handles = [path.open("rb") for path, _role in images]
    try:
        files = [
            (
                "photos",
                (
                    f"{truth['dish']}-{index + 1}{path.suffix or '.png'}",
                    handle,
                    "image/jpeg" if path.suffix.lower() in {".jpg", ".jpeg"} else "image/png",
                ),
            )
            for index, ((path, _role), handle) in enumerate(zip(images, handles, strict=True))
        ]
        response = client.post(
            "/api/meals/analyze",
            data={"metadata": json.dumps(metadata)},
            files=files,
            headers={"X-CSRF-Token": csrf},
        )
    finally:
        for handle in handles:
            handle.close()
    if response.status_code not in (200, 202):
        raise RuntimeError(f"analyze HTTP {response.status_code}: {response.text[:200]}")
    job = response.json()
    job_id = job["job_id"]
    meal_id = job["meal_id"]
    deadline = time.time() + timeout_s
    current: dict[str, Any] = {}
    while time.time() < deadline:
        current = client.get(f"/api/jobs/{job_id}").json()
        if current.get("status") in {"done", "failed"}:
            break
        time.sleep(0.5)
    else:
        current = {"status": "timeout", "error": {"message": "client timeout"}}
    wall_ms = int((time.perf_counter() - started) * 1000)
    meal = client.get(f"/api/meals/{meal_id}").json()
    if current.get("status") == "failed":
        meal.setdefault("status", "failed")
    job_for_row = {
        "attempt": current.get("attempt"),
        "error": (current.get("error") or {}).get("message")
        if isinstance(current.get("error"), dict)
        else current.get("error"),
    }
    return meal, job_for_row, wall_ms


def self_test() -> int:
    truth = {
        "dish": "dish_test",
        "gt_kcal": 200.0,
        "gt_mass": 100.0,
        "gt_fat": 10.0,
        "gt_carb": 20.0,
        "gt_protein": 5.0,
        "n_ingredients": 3,
        "ingredients": [{"name": "test"}],
        "clean": True,
        "exclude_reason": None,
    }
    meal = {
        "title": "test",
        "status": "review",
        "provider": "mock",
        "model": "mock",
        "fallback_used": False,
        "totals": {"kcal": 220.0, "fat_g": 11.0, "carb_g": 22.0, "protein_g": 6.0},
        "totals_range": {"kcal": [180.0, 240.0]},
        "items": [
            {"name": "a", "grams": 60, "kcal": 120, "source": "usda", "confidence": 0.8},
            {"name": "b", "grams": 50, "kcal": 100, "source": "none", "confidence": 0.3},
        ],
        "warnings": [],
        "ambiguities": [],
        "cost_usd": 0.001,
        "latency_ms": 800,
    }
    row = compute_row(truth, meal, {"attempt": 2}, wall_ms=1500)
    assert abs(row["ape"] - 10.0) < 1e-9, row
    assert abs(row["mass_ape"] - 10.0) < 1e-9, row
    assert row["range_covered"] is True
    assert row["unresolved"] == 1
    summary = summarize([row])
    assert summary["n_clean"] == 1
    assert summary["calorie_mape"] == 10.0
    assert summary["calorie_mae"] == 20.0
    assert summary["range_coverage"] == 1.0
    assert summary["unresolved_rate"] == 0.5
    assert summary["attempts_gt1"] == 1
    print("self-test OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="Run offline metric checks")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--images-dir", type=Path, default=DEFAULT_IMAGES)
    # ADR-008 / BENCHMARK Part B: the 45° arm uses one extracted side-camera
    # frame. Omit --side-dir for the 1-photo baseline.
    parser.add_argument(
        "--side-dir",
        type=Path,
        default=None,
        help="Per-dish directory with an extracted side frame (side.jpg); enables the 2-photo arm",
    )
    parser.add_argument(
        "--arm",
        default="1-image",
        help="Label stored in the output JSON (e.g. 1-image, 1+45deg)",
    )
    parser.add_argument("--metadata", type=Path, default=DEFAULT_METADATA)
    parser.add_argument("--ids", type=Path, default=DEFAULT_IDS)
    parser.add_argument("--nutrition-db", type=Path, default=DEFAULT_NUTRITION_DB)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--sleep", type=float, default=0.25)
    parser.add_argument("--provider-label", default="auto")
    parser.add_argument(
        "--out", type=Path, default=ROOT / "data" / "benchmarks" / "n5k_results.json"
    )
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    truths = load_ground_truth(
        args.metadata, args.ids, limit=args.limit, offset=args.offset
    )
    if not truths:
        raise SystemExit("no ground-truth rows found; check --metadata/--ids/--limit")
    password = _password(args.env_file)
    started_at = _now()
    rows: list[dict[str, Any]] = []
    with httpx.Client(
        base_url=args.base_url.rstrip("/"),
        timeout=httpx.Timeout(120.0, connect=10.0),
        follow_redirects=True,
    ) as client:
        csrf = _login(client, password)
        print(f"logged in; {len(truths)} dishes from {args.ids}")
        for index, truth in enumerate(truths, start=1):
            images: list[tuple[Path, str]] = [
                (args.images_dir / truth["dish"] / "rgb.png", "top_down")
            ]
            if args.side_dir is not None:
                images.append((args.side_dir / truth["dish"] / "side.jpg", "angle_45"))
            try:
                meal, job, wall_ms = _analyze_one(
                    client, csrf, truth, images, timeout_s=args.timeout
                )
                row = compute_row(truth, meal, job, wall_ms=wall_ms)
            except Exception as exc:  # noqa: BLE001
                row = {
                    "dish": truth["dish"],
                    "clean": truth["clean"],
                    "exclude_reason": truth["exclude_reason"],
                    "error": f"{type(exc).__name__}: {exc}",
                    "ape": None,
                    "mass_ape": None,
                    "error_kcal": None,
                    "n_ingredients": truth["n_ingredients"],
                    "item_count": 0,
                    "unresolved": 0,
                    "range_covered": False,
                    "cost_usd": 0.0,
                    "wall_ms": 0,
                    "attempt": 0,
                    "provider": None,
                    "model": None,
                    "provider_latency_ms": None,
                }
            rows.append(row)
            print(
                f"[{index:3d}/{len(truths)}] {truth['dish']} "
                f"gt={truth['gt_kcal']:.0f} pred={row.get('pred_kcal', 0):.0f} "
                f"ape={row.get('ape') if row.get('ape') is not None else 'ERR'} "
                f"items={row.get('item_count')} unresolved={row.get('unresolved')}",
                flush=True,
            )
            if args.sleep:
                time.sleep(args.sleep)

    summary = summarize(rows)
    payload = {
        "meta": {
            "dataset": "Nutrition5k overhead depth-test split (USDA-lineage labels)",
            "label": "error against Nutrition5k labels; not independent or Indian accuracy",
            "base_url": args.base_url,
            "provider_label": args.provider_label,
            "arm": args.arm,
            "images_per_meal": 2 if args.side_dir is not None else 1,
            "ids_file": str(args.ids),
            "ids_sha256": _sha256(args.ids),
            "metadata_file": str(args.metadata),
            "metadata_sha256": _sha256(args.metadata),
            "nutrition_db": str(args.nutrition_db),
            "nutrition_manifest": _db_manifest(args.nutrition_db),
            "limit": args.limit,
            "offset": args.offset,
            "started_at": started_at,
            "finished_at": _now(),
        },
        "summary": summary,
        "rows": rows,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    _print_summary(summary)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
