#!/usr/bin/env python3
"""Create/update the local single user, profile, and kitchenware presets."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.auth import password_hash_from_settings, verify_password  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import database, repo  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the GramLens local user")
    parser.add_argument("--email", default=None, help="Optional owner email")
    parser.add_argument("--timezone", default=None, help="IANA timezone override")
    args = parser.parse_args()

    settings = get_settings()
    timezone = args.timezone or settings.timezone
    database.init_db(settings)
    password_hash = password_hash_from_settings(settings)
    with database.transaction(settings) as conn:
        user = repo.first_user(conn)
        if user is None:
            user = repo.create_user(
                conn,
                user_id="user_local",
                email=args.email,
                password_hash=password_hash,
                timezone=timezone,
            )
            action = "created"
        else:
            action = "exists"
            updates: dict[str, str] = {}
            if args.email and not user.get("email"):
                updates["email"] = args.email
            if args.timezone and user.get("timezone") != timezone:
                updates["timezone"] = timezone
            if settings.app_password is not None and not verify_password(
                str(user["password_hash"]), settings.app_password.get_secret_value()
            ):
                repo.update_user_password(conn, user["id"], password_hash)
                updates["password"] = "updated"
            if updates:
                assignments = ", ".join(
                    f"{key} = ?" for key in updates if key != "password"
                )
                values = [value for key, value in updates.items() if key != "password"]
                if assignments:
                    conn.execute(
                        f"UPDATE users SET {assignments} WHERE id = ?",
                        [*values, user["id"]],
                    )
        repo.ensure_profile(conn, user["id"])
        repo.ensure_kitchenware_defaults(conn, user["id"])
        profile = repo.get_profile(conn, user["id"])
        kitchenware = repo.list_kitchenware(conn, user["id"])
    print(
        f"user {action}: {user['id']} email={user.get('email')} "
        f"timezone={user.get('timezone')}"
    )
    print(f"profile: oil_default={profile.get('oil_default') if profile else None}")
    print(f"kitchenware: {len(kitchenware)} item(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
