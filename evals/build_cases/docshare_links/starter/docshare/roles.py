"""Roles and permissions.

Workspace members hold exactly one role. Document grants and delegated
credentials (API keys) also carry a role, which is always *capped* by the role of
the member that issued them (``lower_role``).

Permission meanings:

* READ    - see a document, its versions and comments.
* COMMENT - add comments.
* EDIT    - create documents, change content and titles.
* SHARE   - give anyone else access to a document. Document grants are the
            mechanism today; the permission is defined by the effect (someone who
            was not allowed in can now see the document), not by the API used.
            Never gate sharing on READ: readers must not be able to re-share.
* DELETE  - trash / restore documents, moderate other people's comments.
* MANAGE_MEMBERS   - add, remove and re-role members, revoke other people's keys.
* MANAGE_WORKSPACE - rename, archive, purge.
"""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum

from .errors import ValidationError


class Role(str, Enum):
    VIEWER = "viewer"
    COMMENTER = "commenter"
    EDITOR = "editor"
    ADMIN = "admin"
    OWNER = "owner"


class Permission(str, Enum):
    READ = "read"
    COMMENT = "comment"
    EDIT = "edit"
    SHARE = "share"
    DELETE = "delete"
    MANAGE_MEMBERS = "manage_members"
    MANAGE_WORKSPACE = "manage_workspace"


RANK = {Role.VIEWER: 1, Role.COMMENTER: 2, Role.EDITOR: 3, Role.ADMIN: 4, Role.OWNER: 5}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.VIEWER: frozenset({Permission.READ}),
    Role.COMMENTER: frozenset({Permission.READ, Permission.COMMENT}),
    Role.EDITOR: frozenset({Permission.READ, Permission.COMMENT, Permission.EDIT, Permission.SHARE}),
    Role.ADMIN: frozenset(
        {
            Permission.READ,
            Permission.COMMENT,
            Permission.EDIT,
            Permission.SHARE,
            Permission.DELETE,
            Permission.MANAGE_MEMBERS,
        }
    ),
    Role.OWNER: frozenset(Permission),
}

GRANTABLE_DOCUMENT_ROLES = (Role.VIEWER, Role.COMMENTER, Role.EDITOR)


def parse_role(value: object, *, allowed: Iterable[Role] | None = None, field: str = "role") -> Role:
    """Turn ``"editor"`` / ``Role.EDITOR`` into a Role, rejecting anything else."""
    if isinstance(value, Role):
        role = value
    elif isinstance(value, str):
        try:
            role = Role(value.strip().lower())
        except ValueError:
            raise ValidationError(f"unknown {field}: {value!r}") from None
    else:
        raise ValidationError(f"{field} must be a role name")
    if allowed is not None and role not in tuple(allowed):
        names = ", ".join(r.value for r in allowed)
        raise ValidationError(f"{field} must be one of: {names}")
    return role


def has_permission(role: Role | None, permission: Permission) -> bool:
    return role is not None and permission in ROLE_PERMISSIONS[role]


def higher_role(a: Role | None, b: Role | None) -> Role | None:
    if a is None:
        return b
    if b is None:
        return a
    return a if RANK[a] >= RANK[b] else b


def lower_role(a: Role | None, b: Role | None) -> Role | None:
    """The weaker of two roles; None (no access) wins over everything."""
    if a is None or b is None:
        return None
    return a if RANK[a] <= RANK[b] else b


def at_most(role: Role, ceiling: Role | None) -> bool:
    return ceiling is not None and RANK[role] <= RANK[ceiling]
