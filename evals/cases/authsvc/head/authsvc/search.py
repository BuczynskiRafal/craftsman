"""Session search for administrators.

Backs ``AdminService.search_sessions``, which the admin console calls with the filters and the
sort order of its session table, and the ``search-sessions`` CLI command.

Sorting is ``<key>:<direction>``, e.g. ``last_seen:desc``; the keys are those of
:data:`SORT_COLUMNS`, and ties are broken by the newest session first.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime

from . import pagination, sqlutil
from .clock import Clock, from_epoch, from_iso, from_iso_or_none, to_iso
from .db import Database
from .errors import ValidationError
from .pagination import Page
from .validation import normalize_username

SORT_COLUMNS = {
    "created": "s.created_at",
    "last_seen": "s.last_seen_at",
    "expires": "s.expires_at",
    "user": "u.username",
    "ip": "s.ip",
}
DEFAULT_SORT = "created:desc"
DIRECTION = re.compile(r"asc|desc", re.IGNORECASE)


def order_clause(sort: str) -> str:
    key, _, direction = sort.strip().partition(":")
    if key not in SORT_COLUMNS:
        raise ValidationError(f"cannot sort sessions by {key!r}; use one of {', '.join(SORT_COLUMNS)}")
    direction = direction or "asc"
    if not DIRECTION.match(direction):
        raise ValidationError(f"sort direction must be asc or desc, not {direction!r}")
    return f"ORDER BY {SORT_COLUMNS[key]} {direction.lower()}, s.id DESC"


@dataclass(frozen=True)
class SessionQuery:
    """Filters of a session search; every given filter must match."""

    user: str | None = None
    ip_prefix: str | None = None
    created_since: datetime | None = None
    family_id: str | None = None
    active: bool = False
    sort: str = DEFAULT_SORT
    limit: int | None = None
    offset: int | None = None


@dataclass(frozen=True)
class SessionRow:
    id: int
    user_id: int
    username: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    ip: str
    user_agent: str
    family_id: str | None
    active: bool

    @classmethod
    def from_row(cls, row: sqlite3.Row, now: datetime) -> "SessionRow":
        expires = from_epoch(row["expires_at"])
        revoked = from_iso_or_none(row["revoked_at"])
        return cls(row["id"], row["user_id"], row["username"], from_iso(row["created_at"]),
                   from_iso(row["last_seen_at"]), expires, revoked, row["ip"], row["user_agent"],
                   row["family_id"], revoked is None and expires > now)

    def public(self) -> dict[str, object]:
        return {
            "id": self.id, "user_id": self.user_id, "username": self.username,
            "created_at": to_iso(self.created_at), "last_seen_at": to_iso(self.last_seen_at),
            "expires_at": to_iso(self.expires_at), "revoked": self.revoked_at is not None,
            "ip": self.ip, "user_agent": self.user_agent, "family_id": self.family_id, "active": self.active,
        }


def _filters(query: SessionQuery) -> tuple[list[str], list[object]]:
    clauses: list[str] = []
    params: list[object] = []
    if query.user:
        clauses.append("u.username = ?")
        params.append(normalize_username(query.user))
    if query.ip_prefix:
        clauses.append("s.ip LIKE ? ESCAPE '\\'")
        params.append(sqlutil.like_prefix(query.ip_prefix.strip()))
    if query.created_since is not None:
        clauses.append("s.created_at >= ?")
        params.append(to_iso(query.created_since))
    if query.family_id:
        clauses.append("s.family_id = ?")
        params.append(query.family_id)
    if query.active:
        clauses.append("s.revoked_at IS NULL")
    return clauses, params


FROM = "FROM sessions s JOIN users u ON u.id = s.user_id"


def search_sessions(db: Database, clock: Clock, query: SessionQuery) -> Page[SessionRow]:
    limit, offset = pagination.clamp(query.limit, query.offset)
    order = order_clause(query.sort or DEFAULT_SORT)
    clauses, params = _filters(query)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    total = db.scalar(f"SELECT count(*) {FROM} {where}", params)
    rows = db.query(f"SELECT s.*, u.username {FROM} {where} {order} LIMIT ? OFFSET ?", [*params, limit, offset])
    now = clock.now()
    return Page([SessionRow.from_row(r, now) for r in rows], int(total), limit, offset)
