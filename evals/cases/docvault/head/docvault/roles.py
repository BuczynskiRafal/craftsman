"""Workspace roles.

Roles are ordered: ``viewer`` < ``editor`` < ``admin`` < ``owner``.

* ``viewer`` reads what is visible to it in the workspace; a grant gives it at most ``read``.
  Documents it owns (for example from before a demotion) keep the ``owner`` level.
* ``editor`` also creates documents; grants apply as given.
* ``admin`` manages members (up to ``admin``) and settings and has ``owner`` access to every
  document of the workspace.
* ``owner`` is an admin who can also add, promote and remove owners. A workspace always keeps at
  least one owner.
"""

from __future__ import annotations

from .errors import BadRequest

VIEWER = "viewer"
EDITOR = "editor"
ADMIN = "admin"
OWNER_ROLE = "owner"

ROLES = (VIEWER, EDITOR, ADMIN, OWNER_ROLE)


def rank(role: str) -> int:
    try:
        return ROLES.index(role)
    except ValueError:
        raise ValueError(f"unknown role {role!r}") from None


def at_least(role: str, minimum: str) -> bool:
    return rank(role) >= rank(minimum)


def clean_role(value) -> str:
    if value not in ROLES:
        raise BadRequest(f"role must be one of {', '.join(ROLES)}", field="role")
    return value

