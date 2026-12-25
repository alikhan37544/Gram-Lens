"""Multi-select photo uploads: repeated roles and the 8-photo cap (ADR-008)."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient

from tests.conftest import login, png_image
from tests.helpers import job_for, meal_for


def _post(
    client: TestClient,
    csrf: str,
    roles: list[str],
    *,
    file_count: int | None = None,
    scale_mode: str = "auto",
):
    metadata = {
        "note": "multi-photo",
        "eaten_at": None,
        "photos": [
            {"photo_id": f"p{index + 1}", "role": role}
            for index, role in enumerate(roles)
        ],
        "scale_mode": scale_mode,
        "idempotency_key": str(uuid.uuid4()),
    }
    files = [
        ("photos", (f"meal{i}.png", png_image((190 + i, 170, 110)), "image/png"))
        for i in range(file_count if file_count is not None else len(roles))
    ]
    return client.post(
        "/api/meals/analyze",
        files=files,
        data={"metadata": json.dumps(metadata)},
        headers={"X-CSRF-Token": csrf},
    )


def test_eight_photos_with_repeated_roles_are_accepted(client: TestClient) -> None:
    csrf = login(client)
    roles = [
        "top_down",
        "angle_45",
        "angle_45",
        "scale",
        "label",
        "label",
        "other",
        "other",
    ]
    response = _post(client, csrf, roles)
    assert response.status_code == 202, response.text
    body = response.json()
    job = job_for(client, body["job_id"])
    assert job["status"] == "done", job["error"]
    meal = meal_for(client, body["meal_id"])
    assert len(meal["photos"]) == 8


def test_ninth_upload_rejected_in_default_mode(client: TestClient) -> None:
    csrf = login(client)
    roles = ["top_down"] + ["angle_45"] * 7  # metadata itself stays within 8
    response = _post(client, csrf, roles, file_count=9)
    assert response.status_code == 400
    assert "allows 8" in response.json()["error"]["message"]


def test_ninth_upload_rejected_in_scale_mode_too(client: TestClient) -> None:
    csrf = login(client)
    response = _post(
        client, csrf, ["top_down"] + ["angle_45"] * 7, file_count=9, scale_mode="manual"
    )
    assert response.status_code == 400
    assert "allows 8" in response.json()["error"]["message"]


def test_metadata_overflow_is_rejected(client: TestClient) -> None:
    csrf = login(client)
    response = _post(client, csrf, ["top_down"] + ["other"] * 8, file_count=1)
    assert response.status_code == 400
