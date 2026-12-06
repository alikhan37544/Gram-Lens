"""Idempotency replay and payload-conflict behavior."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from tests.conftest import login
from tests.helpers import analyze_meal, meal_for


def test_replay_returns_same_job_and_meal(client: TestClient) -> None:
    csrf = login(client)
    key = str(uuid.uuid4())
    first = analyze_meal(client, csrf, key=key)
    assert first["response"].status_code == 202
    second = analyze_meal(client, csrf, key=key)
    assert second["response"].status_code == 200
    assert first["response"].json()["job_id"] == second["response"].json()["job_id"]
    assert first["response"].json()["meal_id"] == second["response"].json()["meal_id"]
    meals = client.get("/api/meals").json()["meals"]
    assert len(meals) == 1


def test_same_key_different_payload_conflicts(client: TestClient) -> None:
    csrf = login(client)
    key = str(uuid.uuid4())
    first = analyze_meal(client, csrf, key=key)
    assert first["response"].status_code == 202
    conflict = analyze_meal(client, csrf, key=key, note="completely different meal")
    assert conflict["response"].status_code == 409
    error = conflict["response"].json()["error"]
    assert error["code"] == "idempotency_conflict"
    assert error["request_id"]
    meal_id = first["response"].json()["meal_id"]
    assert meal_for(client, meal_id)["status"] in {"review", "saved"}
