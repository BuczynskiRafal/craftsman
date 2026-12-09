"""Central authorization.

Every public service method that reads or changes tenant data calls
``authorize(ctx, principal, permission, workspace_id=..., document_id=...)`` before
touching the store. Pass ``document_id`` whenever the action targets a document:
restricted documents and document grants are only taken into account then.

Principals are strings ``"<kind>:<id>"``. Each kind has a resolver in ``RESOLVERS``
that turns (principal, workspace, document) into a ``Resolution``:

* ``user:<user_id>`` - workspace membership plus document grants.
* ``key:<key_id>``   - an API key. It acts with ``lower_role(key.scope, owner's
  current role)``, so it loses access the moment its owner does.

Delegated credentials never outlive or outrank the member that issued them: they
are re-resolved through the issuer on every check.

Caching: resolutions are memoized in ``PermissionCache``. The cache is only
correct because

1. every mutator that changes something a resolution depends on (membership,
   roles, grants, credentials, a document's workspace or restriction) calls
   ``ctx.cache.invalidate(...)`` inside the same locked section, and
2. resolvers report ``valid_until`` for anything that expires, so a cached entry
   never outlives the credential behind it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional

from .clock import earliest, is_expired
from .errors import PermissionDenied, ValidationError
from .roles import Permission, Role, has_permission, higher_role, lower_role, RANK


@dataclass(frozen=True)
class Resolution:
    role: Optional[Role]
    valid_until: Optional[datetime] = None


NO_ACCESS = Resolution(None)

CacheKey = tuple  # (principal, workspace_id, document_id)


class PermissionCache:
    def __init__(self) -> None:
        self._entries: dict[CacheKey, Resolution] = {}
        self.hits = 0
        self.misses = 0

    def get(self, key: CacheKey, now: datetime) -> Resolution | None:
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
            return None
        if is_expired(entry.valid_until, now):
            del self._entries[key]
            self.misses += 1
            return None
        self.hits += 1
        return entry

    def put(self, key: CacheKey, resolution: Resolution) -> None:
        self._entries[key] = resolution

    def invalidate(
        self,
        *,
        principal: str | None = None,
        workspace_id: str | None = None,
        document_id: str | None = None,
    ) -> int:
        """Drop entries matching *all* given filters. No filters drops everything."""
        doomed = [
            key
            for key in self._entries
            if (principal is None or key[0] == principal)
            and (workspace_id is None or key[1] == workspace_id)
            and (document_id is None or key[2] == document_id)
        ]
        for key in doomed:
            del self._entries[key]
        return len(doomed)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)


def user_principal(user_id: str) -> str:
    return f"user:{user_id}"


def key_principal(key_id: str) -> str:
    return f"key:{key_id}"


def split_principal(principal: object) -> tuple[str, str]:
    if not isinstance(principal, str) or ":" not in principal:
        raise ValidationError(f"malformed principal: {principal!r}")
    kind, _, ident = principal.partition(":")
    if kind not in RESOLVERS or not ident:
        raise ValidationError(f"unknown principal kind: {principal!r}")
    return kind, ident


def _resolve_user(ctx: Any, user_id: str, workspace_id: str, document_id: str | None) -> Resolution:
    store = ctx.store
    ws = store.workspaces.get(workspace_id)
    if ws is None or ws.archived_at is not None:
        return NO_ACCESS
    member = store.member(workspace_id, user_id)
    member_role = member.role if member else None
    if document_id is None:
        return Resolution(member_role)
    doc = store.documents.get(document_id)
    if doc is None or doc.workspace_id != workspace_id:
        # Unknown here: let the scoped getter answer NotFound for members.
        return Resolution(member_role)
    grant = store.grant(document_id, user_id)
    grant_role = grant.role if grant and grant.workspace_id == workspace_id else None
    if doc.restricted:
        # Restricted documents: only explicit grants, plus admins/owners.
        admin_role = member_role if member_role is not None and RANK[member_role] >= RANK[Role.ADMIN] else None
        return Resolution(higher_role(admin_role, grant_role))
    return Resolution(higher_role(member_role, grant_role))


def _resolve_key(ctx: Any, key_id: str, workspace_id: str, document_id: str | None) -> Resolution:
    key = ctx.store.api_keys.get(key_id)
    if key is None or key.revoked_at is not None or key.workspace_id != workspace_id:
        return NO_ACCESS
    if is_expired(key.expires_at, ctx.clock.now()):
        return NO_ACCESS
    owner = resolve(ctx, key.owner, workspace_id, document_id)
    role = lower_role(key.scope, owner.role)
    if role is None:
        return NO_ACCESS
    return Resolution(role, earliest(key.expires_at, owner.valid_until))


Resolver = Callable[[Any, str, str, Optional[str]], Resolution]

RESOLVERS: dict[str, Resolver] = {
    "user": _resolve_user,
    "key": _resolve_key,
}


def resolve(ctx: Any, principal: str, workspace_id: str, document_id: str | None = None) -> Resolution:
    """Uncached resolution. Prefer ``authorize``/``effective_role``."""
    kind, ident = split_principal(principal)
    return RESOLVERS[kind](ctx, ident, workspace_id, document_id)


def effective_role(ctx: Any, principal: str, workspace_id: str, document_id: str | None = None) -> Role | None:
    key = (principal, workspace_id, document_id)
    now = ctx.clock.now()
    cached = ctx.cache.get(key, now)
    if cached is None:
        cached = resolve(ctx, principal, workspace_id, document_id)
        ctx.cache.put(key, cached)
    return cached.role


def authorize(
    ctx: Any,
    principal: str,
    permission: Permission,
    *,
    workspace_id: str,
    document_id: str | None = None,
) -> Role:
    """Return the principal's role or raise ``PermissionDenied``."""
    role = effective_role(ctx, principal, workspace_id, document_id)
    if not has_permission(role, permission):
        raise PermissionDenied(principal, permission.value, workspace_id, document_id)
    assert role is not None
    return role


def can(ctx: Any, principal: str, permission: Permission, *, workspace_id: str, document_id: str | None = None) -> bool:
    try:
        authorize(ctx, principal, permission, workspace_id=workspace_id, document_id=document_id)
    except PermissionDenied:
        return False
    return True
