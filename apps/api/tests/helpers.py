"""API test helpers (no network)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import png_image


def analyze_meal(
    client: TestClient,
    csrf: str,
    *,
    note: str = "Maa's dal, 1 katori rice and 2 rotis",
    key: str | None = None,
    photos: int = 1,
    oil_level: str | None = None,
    eaten_at: str | None = None,
    meal_category: str | None = None,
) -> dict[str, Any]:
    metadata = {
        "note": note,
        "eaten_at": eaten_at,
        "scale_mode": "auto",
        "idempotency_key": key or str(uuid.uuid4()),
    }
    if oil_level is not None:
        metadata["oil_level"] = oil_level
    if meal_category is not None:
        metadata["meal_category"] = meal_category
    files = [
        ("photos", (f"meal{i}.png", png_image((200 + i, 180, 120)), "image/png"))
        for i in range(photos)
    ]
    response = client.post(
        "/api/meals/analyze",
        files=files,
        data={"metadata": json.dumps(metadata)},
        headers={"X-CSRF-Token": csrf},
    )
    return {"response": response, "metadata": metadata, "files": files}


def job_for(client: TestClient, job_id: str) -> dict[str, Any]:
    response = client.get(f"/api/jobs/{job_id}")
    assert response.status_code == 200, response.text
    return response.json()


def meal_for(client: TestClient, meal_id: str) -> dict[str, Any]:
    response = client.get(f"/api/meals/{meal_id}")
    assert response.status_code == 200, response.text
    return response.json()
