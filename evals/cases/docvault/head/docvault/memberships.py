"""Workspace memberships and roles.

The role of a user in a workspace is read on every request, so :func:`get_role` caches it under
:func:`role_key`; every function here that changes a membership invalidates that key itself. The
role is also an input of the cached document levels (see :func:`docvault.permissions.role_level`),
so a role change drops those too.
"""

from __future__ import annotations

import sqlite3

from . import access, db, roles
from .errors import Conflict, NotFound
from .models import Membership

COLUMNS = "workspace_id, user_id, role, created_at"
NOT_A_MEMBER = ""


def role_key(workspace_id: int, user_id: int) -> str:
    return f"ws:{workspace_id}:role:{user_id}"


def add_member(conn: sqlite3.Connection, cache, clock, workspace_id: int, user_id: int, role: str) -> Membership:
    if role not in roles.ROLES:
        raise ValueError(f"unknown role {role!r}")
    if get_membership(conn, workspace_id, user_id) is not None:
        raise Conflict(f"user {user_id} is already a member", field="user_id")
    db.insert(
        conn,
        "memberships",
        {"workspace_id": workspace_id, "user_id": user_id, "role": role, "created_at": clock.iso()},
    )
    cache.invalidate(role_key(workspace_id, user_id))
    return get_membership(conn, workspace_id, user_id)


def get_membership(conn: sqlite3.Connection, workspace_id: int, user_id: int) -> Membership | None:
    row = db.fetch_one(
        conn, f"SELECT {COLUMNS} FROM memberships WHERE workspace_id = ? AND user_id = ?", (workspace_id, user_id)
    )
    return None if row is None else Membership.from_row(row)


def get_role(conn: sqlite3.Connection, cache, workspace_id: int, user_id: int) -> str:
    """The role of ``user_id`` in the workspace, or :data:`NOT_A_MEMBER` (an empty string)."""
    key = role_key(workspace_id, user_id)
    role = cache.get(key)
    if role is None:
        membership = get_membership(conn, workspace_id, user_id)
        role = NOT_A_MEMBER if membership is None else membership.role
        cache.set(key, role)
    return role


def set_role(conn: sqlite3.Connection, cache, workspace_id: int, user_id: int, role: str) -> Membership:
    if role not in roles.ROLES:
        raise ValueError(f"unknown role {role!r}")
    cursor = conn.execute(
        "UPDATE memberships SET role = ? WHERE workspace_id = ? AND user_id = ?", (role, workspace_id, user_id)
    )
    if cursor.rowcount == 0:
        raise NotFound(f"user {user_id} is not a member")
    cache.invalidate(role_key(workspace_id, user_id))
    access.invalidate_user(cache, user_id)
    return get_membership(conn, workspace_id, user_id)


def remove_member(conn: sqlite3.Connection, cache, workspace_id: int, user_id: int) -> bool:
    """Remove the membership and the user's grants in the workspace."""
    with db.transaction(conn):
        cursor = conn.execute(
            "DELETE FROM memberships WHERE workspace_id = ? AND user_id = ?", (workspace_id, user_id)
        )
        conn.execute("DELETE FROM grants WHERE workspace_id = ? AND user_id = ?", (workspace_id, user_id))
    cache.invalidate(role_key(workspace_id, user_id))
    return cursor.rowcount > 0


def list_members(conn: sqlite3.Connection, workspace_id: int, *, role: str | None = None) -> list[Membership]:
    sql = f"SELECT {COLUMNS} FROM memberships WHERE workspace_id = ?"
    params: list = [workspace_id]
    if role is not None:
        sql += " AND role = ?"
        params.append(role)
    return [Membership.from_row(r) for r in db.fetch_all(conn, sql + " ORDER BY user_id", params)]


def count_role(conn: sqlite3.Connection, workspace_id: int, role: str) -> int:
    return db.fetch_value(
        conn, "SELECT COUNT(*) FROM memberships WHERE workspace_id = ? AND role = ?", (workspace_id, role), default=0
    )


def roles_for_users(conn: sqlite3.Connection, workspace_id: int, user_ids: list[int]) -> dict[int, str]:
    """Role of each of ``user_ids`` that is a member; users that are not members are left out."""
    if not user_ids:
        return {}
    unique = sorted(set(user_ids))
    rows = db.fetch_all(
        conn,
        f"SELECT user_id, role FROM memberships WHERE workspace_id = ? AND user_id IN ({db.placeholders(len(unique))})",
        [workspace_id, *unique],
    )
    return {r["user_id"]: r["role"] for r in rows}
