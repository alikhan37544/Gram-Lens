"""Parameterized SQL for the app database.

Every user-facing read/write is scoped by `user_id`. Multi-row operations
accept an existing connection so callers can wrap them in one transaction.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from app.utils import json_dumps, normalize_meal_category, utc_now_iso

# ---------------------------------------------------------------------------
# Users / profile / kitchenware
# ---------------------------------------------------------------------------


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def get_user(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    return row_dict(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


def revoke_session(conn: sqlite3.Connection, jti: str, expires_at: int) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO revoked_sessions(jti, expires_at, created_at) "
        "VALUES(?, ?, ?)",
        (jti, int(expires_at), utc_now_iso()),
    )


def is_session_revoked(conn: sqlite3.Connection, jti: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM revoked_sessions WHERE jti = ?", (jti,)
    ).fetchone()
    return row is not None


def first_user(conn: sqlite3.Connection) -> dict[str, Any] | None:
    return row_dict(conn.execute("SELECT * FROM users ORDER BY created_at LIMIT 1").fetchone())


def get_user_by_email(conn: sqlite3.Connection, email: str) -> dict[str, Any] | None:
    return row_dict(
        conn.execute(
            "SELECT * FROM users WHERE lower(email) = lower(?)", (email.strip(),)
        ).fetchone()
    )


def get_user_by_google_sub(conn: sqlite3.Connection, google_sub: str) -> dict[str, Any] | None:
    return row_dict(
        conn.execute("SELECT * FROM users WHERE google_sub = ?", (google_sub,)).fetchone()
    )


def list_users(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, email, role, status, auth_provider, timezone, created_at, last_login_at "
        "FROM users ORDER BY created_at"
    ).fetchall()
    return [dict(row) for row in rows]


def create_user(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    email: str | None,
    password_hash: str,
    timezone: str,
    created_at: str | None = None,
    role: str = "member",
    status: str = "active",
    auth_provider: str = "password",
    google_sub: str | None = None,
) -> dict[str, Any]:
    conn.execute(
        "INSERT INTO users(id, email, password_hash, timezone, created_at, role, status, "
        "auth_provider, google_sub) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            user_id,
            email,
            password_hash,
            timezone,
            created_at or utc_now_iso(),
            role,
            status,
            auth_provider,
            google_sub,
        ),
    )
    user = get_user(conn, user_id)
    assert user is not None
    return user


def find_claimable_owner(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The seeded owner account, while it has no email/Google identity yet.

    Production's original `user_local` row was created before Google sign-in
    existed, so it cannot be matched by email. `OWNER_EMAIL` claims this row
    instead of creating a second account that would hide the existing meals.
    """

    return row_dict(
        conn.execute(
            "SELECT * FROM users WHERE role = 'owner' AND google_sub IS NULL "
            "AND (email IS NULL OR trim(email) = '') ORDER BY created_at LIMIT 1"
        ).fetchone()
    )


def update_user_identity(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    email: str | None = None,
    google_sub: str | None = None,
    auth_provider: str | None = None,
) -> None:
    """Fill in identity fields on first OAuth login without clobbering scopes."""

    conn.execute(
        "UPDATE users SET email = COALESCE(?, email), google_sub = COALESCE(?, google_sub), "
        "auth_provider = COALESCE(?, auth_provider), last_login_at = ? WHERE id = ?",
        (email, google_sub, auth_provider, utc_now_iso(), user_id),
    )


def touch_user_login(conn: sqlite3.Connection, user_id: str) -> None:
    conn.execute(
        "UPDATE users SET last_login_at = ? WHERE id = ?", (utc_now_iso(), user_id)
    )


def update_user_scope(
    conn: sqlite3.Connection, user_id: str, *, role: str | None = None, status: str | None = None
) -> dict[str, Any] | None:
    if role is not None:
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    if status is not None:
        conn.execute("UPDATE users SET status = ? WHERE id = ?", (status, user_id))
    return get_user(conn, user_id)


def update_user_password(
    conn: sqlite3.Connection, user_id: str, password_hash: str
) -> None:
    conn.execute(
        "UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id)
    )


def delete_user(conn: sqlite3.Connection, user_id: str) -> int:
    cur = conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return cur.rowcount


def create_device_code(
    conn: sqlite3.Connection,
    *,
    device_code_hash: str,
    user_code: str,
    expires_at: int,
    now: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO device_auth_codes(device_code_hash, user_code, status, created_at, "
        "expires_at) VALUES(?, ?, 'pending', ?, ?)",
        (device_code_hash, user_code, now or utc_now_iso(), int(expires_at)),
    )


def get_device_code_by_user_code(
    conn: sqlite3.Connection, user_code: str
) -> dict[str, Any] | None:
    return row_dict(
        conn.execute(
            "SELECT * FROM device_auth_codes WHERE user_code = ?", (user_code,)
        ).fetchone()
    )


def get_device_code_by_hash(
    conn: sqlite3.Connection, device_code_hash: str
) -> dict[str, Any] | None:
    return row_dict(
        conn.execute(
            "SELECT * FROM device_auth_codes WHERE device_code_hash = ?",
            (device_code_hash,),
        ).fetchone()
    )


def approve_device_code(
    conn: sqlite3.Connection, user_code: str, user_id: str, *, now: str | None = None
) -> int:
    """Bind a pending device code to a user. Returns the row count changed."""

    cur = conn.execute(
        "UPDATE device_auth_codes SET user_id = ?, status = 'approved', approved_at = ? "
        "WHERE user_code = ? AND status = 'pending'",
        (user_id, now or utc_now_iso(), user_code),
    )
    return cur.rowcount


def delete_device_code(conn: sqlite3.Connection, device_code_hash: str) -> None:
    conn.execute(
        "DELETE FROM device_auth_codes WHERE device_code_hash = ?", (device_code_hash,)
    )


def purge_expired_device_codes(conn: sqlite3.Connection, now_epoch: int) -> None:
    conn.execute("DELETE FROM device_auth_codes WHERE expires_at < ?", (int(now_epoch),))


def profile_to_dict(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    from app.utils import json_loads

    return {
        "user_id": row["user_id"],
        "goals": json_loads(row.get("goals_json"), {}),
        "units": row["units"],
        "oil_default": row["oil_default"],
        "dietary": json_loads(row.get("dietary_json"), {}),
        "privacy": json_loads(row.get("privacy_json"), {}),
        "hide_calories": bool(row.get("hide_calories")),
        "updated_at": row["updated_at"],
    }


def get_profile(conn: sqlite3.Connection, user_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)
    ).fetchone()
    return row_dict(row)


def ensure_profile(
    conn: sqlite3.Connection, user_id: str, *, now: str | None = None
) -> dict[str, Any]:
    conn.execute(
        "INSERT OR IGNORE INTO user_profiles(user_id, updated_at) VALUES(?, ?)",
        (user_id, now or utc_now_iso()),
    )
    profile = get_profile(conn, user_id)
    assert profile is not None
    return profile


_PROFILE_COLUMNS = {
    "goals": "goals_json",
    "units": "units",
    "oil_default": "oil_default",
    "dietary": "dietary_json",
    "privacy": "privacy_json",
    "hide_calories": "hide_calories",
}


def update_profile(
    conn: sqlite3.Connection, user_id: str, updates: dict[str, Any]
) -> dict[str, Any] | None:
    fields: list[str] = []
    values: list[Any] = []
    for key, column in _PROFILE_COLUMNS.items():
        if key not in updates or updates[key] is None:
            continue
        value = updates[key]
        if isinstance(value, dict):
            value = json_dumps(value)
        if key == "hide_calories":
            value = 1 if value else 0
        fields.append(f"{column} = ?")
        values.append(value)
    if fields:
        fields.append("updated_at = ?")
        values.append(utc_now_iso())
        values.append(user_id)
        conn.execute(
            f"UPDATE user_profiles SET {', '.join(fields)} WHERE user_id = ?", values
        )
    return get_profile(conn, user_id)


PRESET_KITCHENWARE: list[dict[str, Any]] = [
    {
        "id": "plate_white_26",
        "label": "White dinner plate (26 cm)",
        "type": "plate",
        "shape": "round",
        "diameter_cm": 26.0,
        "height_cm": 2.0,
        "volume_ml": None,
        "fill_fraction": 0.9,
        "tare_weight_g": 420.0,
        "material": "ceramic",
        "color": "white",
        "is_default": 1,
        "source": "preset",
        "confidence": 0.8,
    },
    {
        "id": "katori_steel_150",
        "label": "Steel katori (150 ml)",
        "type": "katori",
        "shape": "round",
        "diameter_cm": 9.0,
        "height_cm": 5.0,
        "volume_ml": 150.0,
        "fill_fraction": 0.8,
        "tare_weight_g": 55.0,
        "material": "steel",
        "color": "silver",
        "is_default": 1,
        "source": "preset",
        "confidence": 0.8,
    },
    {
        "id": "bowl_ceramic_300",
        "label": "Ceramic bowl (300 ml)",
        "type": "bowl",
        "shape": "round",
        "diameter_cm": 12.0,
        "height_cm": 6.0,
        "volume_ml": 300.0,
        "fill_fraction": 0.8,
        "tare_weight_g": 280.0,
        "material": "ceramic",
        "color": "white",
        "is_default": 0,
        "source": "preset",
        "confidence": 0.75,
    },
    {
        "id": "glass_250",
        "label": "Glass (250 ml)",
        "type": "glass",
        "shape": "round",
        "diameter_cm": 6.5,
        "height_cm": 12.0,
        "volume_ml": 250.0,
        "fill_fraction": 0.9,
        "tare_weight_g": 180.0,
        "material": "glass",
        "color": "clear",
        "is_default": 1,
        "source": "preset",
        "confidence": 0.8,
    },
    {
        "id": "tbsp_15",
        "label": "Tablespoon (15 ml)",
        "type": "spoon",
        "shape": "oval",
        "volume_ml": 15.0,
        "fill_fraction": 1.0,
        "is_default": 0,
        "source": "preset",
        "confidence": 0.8,
    },
    {
        "id": "tsp_5",
        "label": "Teaspoon (5 ml)",
        "type": "spoon",
        "shape": "oval",
        "volume_ml": 5.0,
        "fill_fraction": 1.0,
        "is_default": 0,
        "source": "preset",
        "confidence": 0.8,
    },
]


def ensure_kitchenware_defaults(conn: sqlite3.Connection, user_id: str) -> None:
    now = utc_now_iso()
    for item in PRESET_KITCHENWARE:
        conn.execute(
            """
            INSERT OR IGNORE INTO kitchenware(
              id, user_id, label, type, shape, diameter_cm, height_cm, volume_ml,
              volume_basis, fill_fraction, tare_weight_g, material, color,
              is_default, source, confidence, version, created_at, updated_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 'brim_full', ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                item["id"],
                user_id,
                item["label"],
                item["type"],
                item.get("shape"),
                item.get("diameter_cm"),
                item.get("height_cm"),
                item.get("volume_ml"),
                item.get("fill_fraction", 0.8),
                item.get("tare_weight_g"),
                item.get("material"),
                item.get("color"),
                item.get("is_default", 0),
                item["source"],
                item.get("confidence"),
                now,
                now,
            ),
        )


def list_kitchenware(conn: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM kitchenware WHERE user_id = ? ORDER BY type, label", (user_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_kitchenware(conn: sqlite3.Connection, kitchenware_id: str) -> dict[str, Any] | None:
    return row_dict(
        conn.execute("SELECT * FROM kitchenware WHERE id = ?", (kitchenware_id,)).fetchone()
    )


_KITCHENWARE_FIELDS = (
    "label",
    "type",
    "shape",
    "diameter_cm",
    "height_cm",
    "volume_ml",
    "volume_basis",
    "fill_fraction",
    "tare_weight_g",
    "material",
    "color",
    "is_default",
    "source",
    "confidence",
    "photo_path",
)


def replace_kitchenware(
    conn: sqlite3.Connection, user_id: str, items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Replace the user's kitchenware profile; each item is versioned."""

    now = utc_now_iso()
    keep_ids: list[str] = []
    for item in items:
        item_id = str(item["id"])
        keep_ids.append(item_id)
        existing = get_kitchenware(conn, item_id)
        if existing and existing["user_id"] != user_id:
            raise ValueError(f"Kitchenware id belongs to another user: {item_id}")
        values: dict[str, Any] = {
            "label": item["label"],
            "type": item["type"],
            "shape": item.get("shape"),
            "diameter_cm": item.get("diameter_cm"),
            "height_cm": item.get("height_cm"),
            "volume_ml": item.get("volume_ml"),
            "volume_basis": item.get("volume_basis") or "brim_full",
            "fill_fraction": item.get("fill_fraction", 0.8),
            "tare_weight_g": item.get("tare_weight_g"),
            "material": item.get("material"),
            "color": item.get("color"),
            "is_default": 1 if item.get("is_default") else 0,
            "source": item.get("source") or "user_measured",
            "confidence": item.get("confidence"),
            "photo_path": item.get("photo_path"),
        }
        if existing:
            version = int(existing["version"]) + 1
            assignments = ", ".join(f"{field} = ?" for field in _KITCHENWARE_FIELDS)
            conn.execute(
                f"UPDATE kitchenware SET {assignments}, version = ?, updated_at = ? "
                "WHERE id = ? AND user_id = ?",
                [*(values[field] for field in _KITCHENWARE_FIELDS), version, now, item_id, user_id],
            )
        else:
            columns = ", ".join(_KITCHENWARE_FIELDS)
            placeholders = ", ".join("?" for _ in _KITCHENWARE_FIELDS)
            conn.execute(
                f"INSERT INTO kitchenware(id, user_id, {columns}, version, created_at, updated_at) "
                f"VALUES(?, ?, {placeholders}, 1, ?, ?)",
                [item_id, user_id, *(values[field] for field in _KITCHENWARE_FIELDS), now, now],
            )
    placeholders = ",".join("?" for _ in keep_ids) if keep_ids else "''"
    conn.execute(
        f"DELETE FROM kitchenware WHERE user_id = ? AND id NOT IN ({placeholders})",
        [user_id, *keep_ids],
    )
    return list_kitchenware(conn, user_id)


# ---------------------------------------------------------------------------
# Meals / photos / items
# ---------------------------------------------------------------------------


def create_meal(conn: sqlite3.Connection, fields: dict[str, Any]) -> dict[str, Any]:
    columns = [
        "id",
        "user_id",
        "eaten_at",
        "local_date",
        "title",
        "meal_category",
        "note",
        "status",
        "scale_mode",
        "oil_level",
        "photo_paths_json",
        "capture_meta_json",
        "created_at",
        "updated_at",
    ]
    values = [
        fields["id"],
        fields["user_id"],
        fields["eaten_at"],
        fields["local_date"],
        fields.get("title"),
        normalize_meal_category(fields.get("meal_category"), fields["eaten_at"]),
        fields.get("note"),
        fields.get("status", "draft"),
        fields.get("scale_mode", "auto"),
        fields.get("oil_level", "standard"),
        json_dumps(fields.get("photo_paths", [])),
        json_dumps(fields.get("capture_meta", {})),
        fields.get("created_at") or utc_now_iso(),
        fields.get("updated_at") or utc_now_iso(),
    ]
    placeholders = ", ".join("?" for _ in columns)
    conn.execute(f"INSERT INTO meals({', '.join(columns)}) VALUES({placeholders})", values)
    meal = get_meal(conn, fields["id"], fields["user_id"])
    assert meal is not None
    return meal


def get_meal(
    conn: sqlite3.Connection,
    meal_id: str,
    user_id: str | None = None,
    *,
    include_deleted: bool = False,
) -> dict[str, Any] | None:
    clauses = ["id = ?"]
    params: list[Any] = [meal_id]
    if user_id is not None:
        clauses.append("user_id = ?")
        params.append(user_id)
    if not include_deleted:
        clauses.append("deleted_at IS NULL")
    row = conn.execute(
        f"SELECT * FROM meals WHERE {' AND '.join(clauses)}", params
    ).fetchone()
    return row_dict(row)


_MEAL_FIELDS = {
    "title",
    "meal_category",
    "note",
    "status",
    "scale_mode",
    "oil_level",
    "photo_paths_json",
    "capture_meta_json",
    "initial_prediction_json",
    "user_corrected_items_json",
    "totals_json",
    "totals_range_json",
    "prompt_version",
    "provider",
    "model",
    "schema_version",
    "db_version",
    "cost_usd",
    "allowance_usd",
    "latency_ms",
    "eaten_at",
    "local_date",
    "deleted_at",
}


def update_meal(
    conn: sqlite3.Connection, meal_id: str, user_id: str, fields: dict[str, Any]
) -> None:
    updates = {key: value for key, value in fields.items() if key in _MEAL_FIELDS}
    if not updates:
        return
    updates["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(
        f"UPDATE meals SET {assignments} WHERE id = ? AND user_id = ?",
        [*updates.values(), meal_id, user_id],
    )


def list_meals(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
    meal_category: str | None = None,
) -> list[dict[str, Any]]:
    clauses = ["user_id = ?", "deleted_at IS NULL"]
    params: list[Any] = [user_id]
    if meal_category:
        clauses.append("meal_category = ?")
        params.append(meal_category)
    rows = conn.execute(
        f"SELECT * FROM meals WHERE {' AND '.join(clauses)} "
        "ORDER BY eaten_at DESC LIMIT ? OFFSET ?",
        (*params, limit, offset),
    ).fetchall()
    return [dict(row) for row in rows]


def list_all_meals(conn: sqlite3.Connection, user_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM meals WHERE user_id = ? ORDER BY eaten_at DESC", (user_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def list_meals_for_date(
    conn: sqlite3.Connection, user_id: str, local_date: str
) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM meals WHERE user_id = ? AND local_date = ? AND deleted_at IS NULL "
        "ORDER BY eaten_at ASC",
        (user_id, local_date),
    ).fetchall()
    return [dict(row) for row in rows]


def insert_meal_photo(conn: sqlite3.Connection, fields: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO meal_photos(
          id, meal_id, role, path, thumb_path, width, height, captured_at,
          blur_score, exif_json, crop_json, created_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fields["id"],
            fields["meal_id"],
            fields["role"],
            fields["path"],
            fields.get("thumb_path"),
            fields.get("width"),
            fields.get("height"),
            fields.get("captured_at"),
            fields.get("blur_score"),
            json_dumps(fields["exif"]) if fields.get("exif") is not None else None,
            json_dumps(fields["crop"]) if fields.get("crop") is not None else None,
            fields.get("created_at") or utc_now_iso(),
        ),
    )


def list_meal_photos(conn: sqlite3.Connection, meal_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM meal_photos WHERE meal_id = ? ORDER BY created_at, id", (meal_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def get_photo_for_user(
    conn: sqlite3.Connection, photo_id: str, user_id: str
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT p.* FROM meal_photos p
        JOIN meals m ON m.id = p.meal_id
        WHERE p.id = ? AND m.user_id = ? AND m.deleted_at IS NULL
        """,
        (photo_id, user_id),
    ).fetchone()
    return row_dict(row)


def delete_meal_children(conn: sqlite3.Connection, meal_id: str) -> None:
    conn.execute("DELETE FROM meal_photos WHERE meal_id = ?", (meal_id,))
    conn.execute("DELETE FROM meal_items WHERE meal_id = ?", (meal_id,))
    conn.execute("DELETE FROM llm_calls WHERE meal_id = ?", (meal_id,))
    conn.execute("DELETE FROM grounding_traces WHERE meal_id = ?", (meal_id,))
    conn.execute("DELETE FROM corrections WHERE meal_id = ?", (meal_id,))
    conn.execute("DELETE FROM jobs WHERE meal_id = ?", (meal_id,))


def delete_meal_row(conn: sqlite3.Connection, meal_id: str, user_id: str) -> int:
    """Hard-delete a meal after its children and files have been removed."""
    cur = conn.execute("DELETE FROM meals WHERE id = ? AND user_id = ?", (meal_id, user_id))
    return cur.rowcount


_ITEM_COLUMNS = (
    "id",
    "meal_id",
    "temp_id",
    "name",
    "brand",
    "grams",
    "grams_low",
    "grams_high",
    "unit",
    "per_100g_json",
    "source",
    "source_id",
    "label_id",
    "scale_reading_id",
    "photo_ids_json",
    "helpings",
    "eaten_fraction",
    "evidence",
    "confidence",
    "oil_delta_g",
    "oil_basis",
    "cooking_method",
    "state",
    "is_user_corrected",
    "created_at",
)


def insert_meal_item(conn: sqlite3.Connection, fields: dict[str, Any]) -> None:
    values = [
        fields["id"],
        fields["meal_id"],
        fields.get("temp_id") or fields["id"],
        fields["name"],
        fields.get("brand"),
        float(fields.get("grams", 0)),
        fields.get("grams_low"),
        fields.get("grams_high"),
        fields.get("unit"),
        json_dumps(fields.get("per_100g") or {}),
        fields.get("source") or "none",
        fields.get("source_id"),
        fields.get("label_id"),
        fields.get("scale_reading_id"),
        json_dumps(fields.get("photo_ids") or []),
        float(fields.get("helpings") or 1.0),
        float(fields.get("eaten_fraction", 1.0)),
        fields.get("evidence"),
        fields.get("confidence"),
        float(fields.get("oil_delta_g", 0)),
        fields.get("oil_basis") or "unknown",
        fields.get("cooking_method"),
        fields.get("state"),
        1 if fields.get("is_user_corrected") else 0,
        fields.get("created_at") or utc_now_iso(),
    ]
    placeholders = ", ".join("?" for _ in _ITEM_COLUMNS)
    conn.execute(
        f"INSERT INTO meal_items({', '.join(_ITEM_COLUMNS)}) VALUES({placeholders})",
        values,
    )


def list_meal_items(conn: sqlite3.Connection, meal_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM meal_items WHERE meal_id = ? ORDER BY created_at, rowid", (meal_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def delete_meal_items(conn: sqlite3.Connection, meal_id: str) -> None:
    conn.execute("DELETE FROM meal_items WHERE meal_id = ?", (meal_id,))


_ITEM_UPDATE_FIELDS = {
    "name",
    "brand",
    "grams",
    "grams_low",
    "grams_high",
    "unit",
    "per_100g_json",
    "source",
    "source_id",
    "label_id",
    "scale_reading_id",
    "photo_ids_json",
    "helpings",
    "eaten_fraction",
    "evidence",
    "confidence",
    "oil_delta_g",
    "oil_basis",
    "cooking_method",
    "state",
    "is_user_corrected",
}


def update_meal_item(
    conn: sqlite3.Connection, item_id: str, meal_id: str, fields: dict[str, Any]
) -> None:
    updates = {key: value for key, value in fields.items() if key in _ITEM_UPDATE_FIELDS}
    if not updates:
        return
    assignments = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(
        f"UPDATE meal_items SET {assignments} WHERE id = ? AND meal_id = ?",
        [*updates.values(), item_id, meal_id],
    )


def delete_meal_item(conn: sqlite3.Connection, item_id: str, meal_id: str) -> None:
    conn.execute("DELETE FROM meal_items WHERE id = ? AND meal_id = ?", (item_id, meal_id))


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------


def create_job(conn: sqlite3.Connection, fields: dict[str, Any]) -> dict[str, Any]:
    now = fields.get("created_at") or utc_now_iso()
    conn.execute(
        """
        INSERT INTO jobs(
          id, meal_id, idempotency_key, payload_hash, status, stage, progress,
          attempts, heartbeat_at, provider, cost_usd, allowance_usd, error,
          created_at, updated_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fields["id"],
            fields["meal_id"],
            fields["idempotency_key"],
            fields.get("payload_hash"),
            fields.get("status", "queued"),
            fields.get("stage", "uploaded"),
            fields.get("progress", 0.0),
            fields.get("attempts", 0),
            fields.get("heartbeat_at"),
            fields.get("provider"),
            fields.get("cost_usd", 0.0),
            fields.get("allowance_usd"),
            fields.get("error"),
            now,
            now,
        ),
    )
    job = get_job(conn, fields["id"])
    assert job is not None
    return job


def get_job(conn: sqlite3.Connection, job_id: str) -> dict[str, Any] | None:
    return row_dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())


def get_job_for_user(
    conn: sqlite3.Connection, job_id: str, user_id: str
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT j.* FROM jobs j JOIN meals m ON m.id = j.meal_id
        WHERE j.id = ? AND m.user_id = ?
        """,
        (job_id, user_id),
    ).fetchone()
    return row_dict(row)


def find_job_by_idempotency(
    conn: sqlite3.Connection, user_id: str, idempotency_key: str
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT j.* FROM jobs j JOIN meals m ON m.id = j.meal_id
        WHERE m.user_id = ? AND j.idempotency_key = ?
        """,
        (user_id, idempotency_key),
    ).fetchone()
    return row_dict(row)


_JOB_FIELDS = {
    "status",
    "stage",
    "progress",
    "attempts",
    "heartbeat_at",
    "provider",
    "cost_usd",
    "allowance_usd",
    "error",
    "payload_hash",
}


def update_job(conn: sqlite3.Connection, job_id: str, fields: dict[str, Any]) -> None:
    updates = {key: value for key, value in fields.items() if key in _JOB_FIELDS}
    if not updates:
        return
    updates["updated_at"] = utc_now_iso()
    assignments = ", ".join(f"{key} = ?" for key in updates)
    conn.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", [*updates.values(), job_id])


def stale_jobs(conn: sqlite3.Connection, cutoff_iso: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM jobs
        WHERE (status = 'queued' AND heartbeat_at IS NULL)
           OR (
             status = 'processing'
             AND (heartbeat_at IS NULL OR heartbeat_at < ?)
             AND created_at < ?
           )
        """,
        (cutoff_iso, cutoff_iso),
    ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# LLM calls / grounding / corrections
# ---------------------------------------------------------------------------


def add_llm_call(conn: sqlite3.Connection, fields: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO llm_calls(
          id, meal_id, stage, provider, model, attempt, billing_source,
          prompt_version, input_tokens, cached_tokens, output_tokens, cost_usd,
          allowance_usd, usage_json, latency_ms, status, error, raw_response_path,
          created_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fields["id"],
            fields.get("meal_id"),
            fields["stage"],
            fields["provider"],
            fields["model"],
            fields.get("attempt", 1),
            fields.get("billing_source"),
            fields.get("prompt_version"),
            fields.get("input_tokens"),
            fields.get("cached_tokens"),
            fields.get("output_tokens"),
            fields.get("cost_usd"),
            fields.get("allowance_usd"),
            json_dumps(fields.get("usage") or {}),
            fields.get("latency_ms"),
            fields.get("status", "ok"),
            fields.get("error"),
            fields.get("raw_response_path"),
            fields.get("created_at") or utc_now_iso(),
        ),
    )


def add_grounding_trace(conn: sqlite3.Connection, fields: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO grounding_traces(
          id, meal_id, item_temp_id, tier, query, candidates_json, chosen_json,
          source_url, confidence, created_at
        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fields["id"],
            fields["meal_id"],
            fields.get("item_temp_id"),
            fields["tier"],
            fields.get("query"),
            json_dumps(fields.get("candidates") or []),
            json_dumps(fields.get("chosen")) if fields.get("chosen") is not None else None,
            fields.get("source_url"),
            fields.get("confidence"),
            fields.get("created_at") or utc_now_iso(),
        ),
    )


def list_grounding_traces(conn: sqlite3.Connection, meal_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM grounding_traces WHERE meal_id = ? ORDER BY created_at", (meal_id,)
    ).fetchall()
    return [dict(row) for row in rows]


def add_correction(conn: sqlite3.Connection, fields: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO corrections(id, meal_id, item_id, field, old_value, new_value, created_at)
        VALUES(?, ?, ?, ?, ?, ?, ?)
        """,
        (
            fields["id"],
            fields["meal_id"],
            fields.get("item_id"),
            fields["field"],
            fields.get("old_value"),
            fields.get("new_value"),
            fields.get("created_at") or utc_now_iso(),
        ),
    )


# ---------------------------------------------------------------------------
# Personal foods
# ---------------------------------------------------------------------------


def find_personal_food(
    conn: sqlite3.Connection, user_id: str, normalized_name: str, brand: str | None = None
) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT * FROM personal_foods WHERE user_id = ? AND normalized_name = ? "
        "AND COALESCE(brand, '') = COALESCE(?, '')",
        (user_id, normalized_name, brand),
    ).fetchone()
    return row_dict(row)


def search_personal_foods(
    conn: sqlite3.Connection, user_id: str, query: str, limit: int = 10
) -> list[dict[str, Any]]:
    from app.utils import normalize_name

    normalized = normalize_name(query)
    if not normalized:
        rows = conn.execute(
            "SELECT * FROM personal_foods WHERE user_id = ? ORDER BY use_count DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
        return [dict(row) for row in rows]
    like = f"%{normalized}%"
    rows = conn.execute(
        "SELECT * FROM personal_foods WHERE user_id = ? AND normalized_name LIKE ? "
        "ORDER BY use_count DESC, last_used_at DESC LIMIT ?",
        (user_id, like, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def get_personal_food(
    conn: sqlite3.Connection, user_id: str, food_id: str
) -> dict[str, Any] | None:
    return row_dict(
        conn.execute(
            "SELECT * FROM personal_foods WHERE id = ? AND user_id = ?",
            (food_id, user_id),
        ).fetchone()
    )


def upsert_personal_food(
    conn: sqlite3.Connection,
    user_id: str,
    *,
    display_name: str,
    per_100g: dict[str, Any],
    brand: str | None = None,
    portion: dict[str, Any] | None = None,
    source: str = "user",
    source_url: str | None = None,
    increment_use: bool = False,
) -> dict[str, Any]:
    from app.utils import new_id, normalize_name, utc_now_iso

    normalized = normalize_name(display_name)
    now = utc_now_iso()
    existing = find_personal_food(conn, user_id, normalized, brand)
    if existing:
        conn.execute(
            "UPDATE personal_foods SET display_name = ?, per_100g_json = ?, portion_json = ?, "
            "source = ?, source_url = ?, use_count = use_count + ?, last_used_at = ?, "
            "updated_at = ? "
            "WHERE id = ? AND user_id = ?",
            (
                display_name,
                json_dumps(per_100g),
                json_dumps(portion) if portion is not None else existing.get("portion_json"),
                source,
                source_url,
                1 if increment_use else 0,
                now,
                now,
                existing["id"],
                user_id,
            ),
        )
        updated = get_personal_food(conn, user_id, existing["id"])
        assert updated is not None
        return updated
    food_id = new_id("pf")
    conn.execute(
        "INSERT INTO personal_foods("
        "id, user_id, normalized_name, display_name, brand, per_100g_json, portion_json, "
        "source, source_url, use_count, last_used_at, updated_at"
        ") VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            food_id,
            user_id,
            normalized,
            display_name,
            brand,
            json_dumps(per_100g),
            json_dumps(portion) if portion is not None else None,
            source,
            source_url,
            1 if increment_use else 0,
            now if increment_use else None,
            now,
        ),
    )
    created = get_personal_food(conn, user_id, food_id)
    assert created is not None
    return created


def list_personal_foods(
    conn: sqlite3.Connection, user_id: str, limit: int = 500
) -> list[dict[str, Any]]:
    """All personal foods for a user, most-used first.

    The personal cache is small (one person's corrections), so the grounder
    can afford to score every row instead of relying on a SQL substring match.
    """

    rows = conn.execute(
        "SELECT * FROM personal_foods WHERE user_id = ? "
        "ORDER BY use_count DESC, last_used_at DESC, display_name LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [dict(row) for row in rows]


def touch_personal_food(conn: sqlite3.Connection, user_id: str, food_id: str) -> None:
    conn.execute(
        "UPDATE personal_foods SET use_count = use_count + 1, last_used_at = ?, updated_at = ? "
        "WHERE id = ? AND user_id = ?",
        (utc_now_iso(), utc_now_iso(), food_id, user_id),
    )


# ---------------------------------------------------------------------------
# Cost accounting / export
# ---------------------------------------------------------------------------


def cost_since(conn: sqlite3.Connection, since_iso: str) -> float:
    row = conn.execute(
        "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM llm_calls WHERE created_at >= ?",
        (since_iso,),
    ).fetchone()
    return float(row["total"] if row else 0.0)


def daily_cost(conn: sqlite3.Connection, day_start_iso: str) -> float:
    return cost_since(conn, day_start_iso)


def monthly_cost(conn: sqlite3.Connection, month_start_iso: str) -> float:
    return cost_since(conn, month_start_iso)


def user_cost_since(conn: sqlite3.Connection, user_id: str, since_iso: str) -> float:
    row = conn.execute(
        "SELECT COALESCE(SUM(c.cost_usd), 0) AS total FROM llm_calls c "
        "JOIN meals m ON m.id = c.meal_id "
        "WHERE m.user_id = ? AND c.created_at >= ?",
        (user_id, since_iso),
    ).fetchone()
    return float(row["total"] or 0.0)


def count_user_meals_since(
    conn: sqlite3.Connection, user_id: str, since_iso: str
) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS n FROM meals WHERE user_id = ? AND created_at >= ? "
        "AND deleted_at IS NULL",
        (user_id, since_iso),
    ).fetchone()
    return int(row["n"] or 0)


def export_rows(conn: sqlite3.Connection, user_id: str) -> dict[str, Any]:
    meals = conn.execute(
        "SELECT * FROM meals WHERE user_id = ? ORDER BY eaten_at", (user_id,)
    ).fetchall()
    meal_ids = [row["id"] for row in meals]
    placeholders = ",".join("?" for _ in meal_ids) if meal_ids else "''"
    items = conn.execute(
        f"SELECT * FROM meal_items WHERE meal_id IN ({placeholders}) ORDER BY created_at",
        meal_ids,
    ).fetchall()
    photos = conn.execute(
        f"SELECT * FROM meal_photos WHERE meal_id IN ({placeholders}) ORDER BY created_at",
        meal_ids,
    ).fetchall()
    corrections = conn.execute(
        f"SELECT * FROM corrections WHERE meal_id IN ({placeholders}) ORDER BY created_at",
        meal_ids,
    ).fetchall()
    return {
        "meals": [dict(row) for row in meals],
        "items": [dict(row) for row in items],
        "photos": [dict(row) for row in photos],
        "corrections": [dict(row) for row in corrections],
        "personal_foods": list_personal_foods(conn, user_id),
        "profile": get_profile(conn, user_id),
        "kitchenware": list_kitchenware(conn, user_id),
    }
