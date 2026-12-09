"""Scopes: what a single credential may be used for.

A scope is a permission name (``sessions:read``) or a wildcard for one resource (``sessions:*``).
A request is allowed when the user's roles grant the permission *and* the credential's scopes
cover it. A credential without scopes (``None``) is limited by the roles alone: sessions from a
password login, and every API or refresh token issued before scopes existed, which keep working
as they did.

Scopes are stored as one space separated, sorted string; ``None`` is stored as NULL.
"""

from __future__ import annotations

from typing import Iterable

from .errors import InsufficientScope, ValidationError
from .roles import ALL_PERMISSIONS

Scopes = tuple[str, ...]

RESOURCES = frozenset(p.split(":", 1)[0] for p in ALL_PERMISSIONS)


def _check(scope: str) -> str:
    resource, sep, action = scope.partition(":")
    if not sep or not action:
        raise ValidationError(f"not a scope: {scope!r} (use resource:action)")
    if action == "*":
        if resource not in RESOURCES:
            raise ValidationError(f"unknown resource in scope {scope!r}")
    elif scope not in ALL_PERMISSIONS:
        raise ValidationError(f"unknown scope {scope!r}")
    return scope


def parse(values: str | Iterable[str] | None) -> Scopes | None:
    """Validate and normalise requested scopes; ``None`` means "no restriction"."""
    if values is None:
        return None
    items = values.split() if isinstance(values, str) else [v for value in values for v in value.split()]
    cleaned = sorted({_check(item.strip().lower()) for item in items if item.strip()})
    if not cleaned:
        raise ValidationError("give at least one scope, or none at all for an unrestricted credential")
    return tuple(cleaned)


def encode(scopes: Scopes | None) -> str | None:
    return None if scopes is None else " ".join(scopes)


def decode(stored: str | None) -> Scopes | None:
    return None if stored is None else tuple(stored.split())


def allows(granted: Scopes | None, permission: str) -> bool:
    """Whether a credential with ``granted`` scopes may be used for ``permission``."""
    if granted is None:
        return True
    resource = permission.split(":", 1)[0]
    return permission in granted or f"{resource}:*" in granted


def expand(granted: Scopes) -> frozenset[str]:
    """The permissions a scope list stands for."""
    return frozenset(p for p in ALL_PERMISSIONS if allows(granted, p))


def ensure_within(requested: Scopes | None, permissions: frozenset[str]) -> None:
    """Refuse scopes that name a permission the user does not have.

    A credential can only ever narrow what its user may do; asking for more than that is an
    error rather than being silently cut down, so the caller learns that the token would not work.
    """
    if requested is None:
        return
    missing = sorted(expand(requested) - permissions)
    if missing:
        raise InsufficientScope(f"cannot grant scopes the user does not have: {', '.join(missing)}")


def narrower(requested: Scopes | None, ceiling: Scopes | None) -> Scopes | None:
    """``requested`` limited to ``ceiling``: a credential derived from another never gets more."""
    if ceiling is None:
        return requested
    if requested is None:
        return ceiling
    allowed = tuple(s for s in requested if s in ceiling or allows(ceiling, s))
    if not allowed:
        raise InsufficientScope("none of the requested scopes is covered by the credential")
    return allowed
