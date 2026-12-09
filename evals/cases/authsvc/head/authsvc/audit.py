"""Append-only audit log.

Every security relevant event is recorded with the acting user (``actor_id``), the user it was
done to (``subject_id``) and a JSON ``detail``. Raw tokens and passwords never go into the log.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from . import pagination
from .clock import Clock, from_iso, to_iso
from .db import Database

LOGIN_OK = "login.ok"
LOGIN_FAILED = "login.failed"
LOGIN_RATE_LIMITED = "login.rate_limited"
LOGOUT = "logout"
PASSWORD_CHANGED = "password.changed"
PASSWORD_RESET = "password.reset"
PASSWORD_REHASHED = "password.rehashed"
USER_CREATED = "user.created"
USER_DISABLED = "user.disabled"
USER_ENABLED = "user.enabled"
ROLE_GRANTED = "role.granted"
ROLE_REVOKED = "role.revoked"
SESSION_REVOKED = "session.revoked"
SESSIONS_REVOKED_ALL = "sessions.revoked_all"
TOKEN_CREATED = "token.created"
TOKEN_REVOKED = "token.revoked"
TOKEN_VALUE_REVOKED = "token.value_revoked"
REFRESH_ISSUED = "refresh.issued"
REFRESH_ROTATED = "refresh.rotated"
REFRESH_REUSED = "refresh.reused"
FAMILY_REVOKED = "family.revoked"


@dataclass(frozen=True)
class AuditEntry:
    id: int
    at: datetime
    event: str
    actor_id: int | None
    subject_id: int | None
    ip: str
    detail: dict[str, Any]


class AuditLog:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    def record(
        self, event: str, *, actor_id: int | None = None, subject_id: int | None = None, ip: str = "",
        **detail: Any,
    ) -> int:
        cursor = self.db.execute(
            "INSERT INTO audit_log (at, event, actor_id, subject_id, ip, detail) VALUES (?, ?, ?, ?, ?, ?)",
            (to_iso(self.clock.now()), event, actor_id, subject_id, ip, json.dumps(detail, sort_keys=True)),
        )
        return int(cursor.lastrowid)

    def query(
        self, *, event: str | None = None, subject_id: int | None = None, actor_id: int | None = None,
        since: datetime | None = None, limit: int | None = None, offset: int | None = None,
    ) -> list[AuditEntry]:
        limit, offset = pagination.clamp(limit, offset)
        clauses, params = [], []
        if event is not None:
            clauses.append("event = ?")
            params.append(event)
        if subject_id is not None:
            clauses.append("subject_id = ?")
            params.append(subject_id)
        if actor_id is not None:
            clauses.append("actor_id = ?")
            params.append(actor_id)
        if since is not None:
            clauses.append("at >= ?")
            params.append(to_iso(since))
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = self.db.query(
            f"SELECT * FROM audit_log {where} ORDER BY at DESC, id DESC LIMIT ? OFFSET ?", [*params, limit, offset]
        )
        return [
            AuditEntry(r["id"], from_iso(r["at"]), r["event"], r["actor_id"], r["subject_id"], r["ip"],
                       json.loads(r["detail"]))
            for r in rows
        ]

    def prune(self, older_than: datetime) -> int:
        return self.db.execute("DELETE FROM audit_log WHERE at < ?", (to_iso(older_than),)).rowcount
