"""Reports for the weekly security e-mail and the admin dashboard."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any, Protocol

from . import audit
from .audit import AuditLog
from .clock import Clock, from_iso
from .roles import ROLE_PERMISSIONS, RoleStore


class TokenLister(Protocol):
    def list_tokens(self, user_id: int | None = None, include_revoked: bool = False) -> list[dict[str, Any]]: ...


def expiring_api_tokens(store: TokenLister, clock: Clock, within: timedelta = timedelta(days=14)) -> list[dict[str, Any]]:
    """Live API tokens that expire within ``within``, soonest first, with ``days_left`` added."""
    now = clock.now()
    horizon = now + within
    soon = []
    for token in store.list_tokens():
        expires = from_iso(token["expires_at"])
        if now < expires <= horizon:
            soon.append({**token, "days_left": (expires - now).days})
    soon.sort(key=lambda t: (t["days_left"], t["id"]))
    return soon


def failed_logins_by_ip(log: AuditLog, since: datetime, top: int = 10) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    offset = 0
    while True:
        batch = log.query(event=audit.LOGIN_FAILED, since=since, limit=500, offset=offset)
        counts.update(entry.ip or "-" for entry in batch)
        if len(batch) < 500:
            break
        offset += 500
    return counts.most_common(top)


def role_counts(roles: RoleStore) -> dict[str, int]:
    return {role: roles.count_with_role(role) for role in sorted(ROLE_PERMISSIONS)}


def weekly_summary(log: AuditLog, roles: RoleStore, store: TokenLister, clock: Clock) -> dict[str, Any]:
    since = clock.now() - timedelta(days=7)
    return {
        "failed_logins_by_ip": failed_logins_by_ip(log, since),
        "roles": role_counts(roles),
        "expiring_api_tokens": [
            {"id": t["id"], "user_id": t["user_id"], "name": t["name"], "days_left": t["days_left"]}
            for t in expiring_api_tokens(store, clock)
        ],
    }
