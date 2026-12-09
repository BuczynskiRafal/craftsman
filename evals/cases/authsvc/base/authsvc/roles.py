"""Roles and the permissions they grant.

A permission is a ``resource:action`` string. Code asks :meth:`RoleStore.require` for the
permission an operation needs; it never checks role names directly, so a role can be changed in
:data:`ROLE_PERMISSIONS` without touching callers.
"""

from __future__ import annotations

from .clock import Clock, to_iso
from .db import Database
from .errors import PermissionDenied, ValidationError

ALL_PERMISSIONS = frozenset({
    "users:read", "users:write", "users:disable",
    "roles:write",
    "sessions:read", "sessions:revoke",
    "tokens:read", "tokens:write", "tokens:revoke",
    "audit:read",
    "self:read", "self:write",
})

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "admin": ALL_PERMISSIONS,
    "support": frozenset({"users:read", "sessions:read", "sessions:revoke", "tokens:read", "audit:read",
                          "self:read", "self:write"}),
    "auditor": frozenset({"users:read", "audit:read", "self:read"}),
    "user": frozenset({"self:read", "self:write", "tokens:write"}),
}

DEFAULT_ROLE = "user"


class RoleStore:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    def grant(self, user_id: int, role: str, granted_by: int | None = None) -> bool:
        """Give ``role`` to the user; False when the user already had it."""
        if role not in ROLE_PERMISSIONS:
            raise ValidationError(f"unknown role {role!r}")
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO user_roles (user_id, role, granted_at, granted_by) VALUES (?, ?, ?, ?)",
            (user_id, role, to_iso(self.clock.now()), granted_by),
        )
        return cursor.rowcount == 1

    def revoke(self, user_id: int, role: str) -> bool:
        cursor = self.db.execute("DELETE FROM user_roles WHERE user_id = ? AND role = ?", (user_id, role))
        return cursor.rowcount == 1

    def roles_for(self, user_id: int) -> list[str]:
        rows = self.db.query("SELECT role FROM user_roles WHERE user_id = ? ORDER BY role", (user_id,))
        return [r["role"] for r in rows]

    def permissions_for(self, user_id: int) -> frozenset[str]:
        granted: set[str] = set()
        for role in self.roles_for(user_id):
            granted |= ROLE_PERMISSIONS.get(role, frozenset())
        return frozenset(granted)

    def has_permission(self, user_id: int, permission: str) -> bool:
        return permission in self.permissions_for(user_id)

    def require(self, user_id: int, permission: str) -> None:
        if not self.has_permission(user_id, permission):
            raise PermissionDenied(f"user {user_id} lacks {permission}")

    def count_with_role(self, role: str) -> int:
        return int(self.db.scalar("SELECT count(*) FROM user_roles WHERE role = ?", (role,)))
