"""Owner-only user administration (scopes).

`role` decides what an account may do (ADR-014):
  owner  — everything, including this route
  member — read/write their own meals
  viewer — read-only; refused centrally by `require_user`

`status` disables an account without deleting its data, so revoking a tester is
one PATCH instead of a destructive delete.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.auth import ROLE_OWNER, require_role
from app.db import database, repo
from app.errors import AppError
from app.models import UserAdminOut, UserScopeUpdate

router = APIRouter(prefix="/api/users", tags=["users"])


def _admin_out(user: dict) -> UserAdminOut:
    return UserAdminOut(
        id=user["id"],
        email=user.get("email"),
        role=user.get("role") or "member",
        status=user.get("status") or "active",
        auth_provider=user.get("auth_provider") or "password",
        timezone=user["timezone"],
        created_at=user["created_at"],
        last_login_at=user.get("last_login_at"),
    )


@router.get("", response_model=list[UserAdminOut])
def list_users(
    request: Request,
    _owner: dict = Depends(require_role(ROLE_OWNER)),  # noqa: B008
) -> list[UserAdminOut]:
    settings = request.app.state.settings
    with database.read_connection(settings) as conn:
        return [_admin_out(user) for user in repo.list_users(conn)]


@router.patch("/{user_id}", response_model=UserAdminOut)
def update_user_scope(
    request: Request,
    user_id: str,
    body: UserScopeUpdate,
    owner: dict = Depends(require_role(ROLE_OWNER)),  # noqa: B008
) -> UserAdminOut:
    settings = request.app.state.settings
    if body.role is None and body.status is None:
        raise AppError("bad_request", "Provide role and/or status.", status_code=400)
    with database.transaction(settings) as conn:
        target = repo.get_user(conn, user_id)
        if target is None:
            raise AppError("not_found", "User not found.", status_code=404)
        if target["id"] == owner["id"] and (
            body.role in {"member", "viewer"} or body.status == "disabled"
        ):
            raise AppError(
                "bad_request",
                "You cannot downgrade or disable your own owner account.",
                status_code=400,
            )
        if (
            target.get("role") == ROLE_OWNER
            and (body.role in {"member", "viewer"} or body.status == "disabled")
            and sum(1 for u in repo.list_users(conn) if u["role"] == ROLE_OWNER) <= 1
        ):
            raise AppError(
                "bad_request", "At least one active owner must remain.", status_code=400
            )
        updated = repo.update_user_scope(
            conn, user_id, role=body.role, status=body.status
        )
    if updated is None:
        raise AppError("not_found", "User not found.", status_code=404)
    return _admin_out(updated)
