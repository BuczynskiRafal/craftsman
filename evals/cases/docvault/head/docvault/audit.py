"""Audit log.

Every state change made through a handler is recorded with :func:`record` in the same request,
after the change succeeded, with the workspace it happened in (None for account-level events such
as logins). Entries are never updated; :func:`prune` removes old ones.
"""

from __future__ import annotations

import json
import sqlite3

from . import db
from .clock import days_ago_iso
from .models import AuditEntry

COLUMNS = "id, workspace_id, actor_id, action, target_type, target_id, details, created_at"


def record(
    conn: sqlite3.Connection,
    clock,
    actor_id: int | None,
    action: str,
    target_type: str,
    target_id,
    details: dict | None = None,
    *,
    workspace_id: int | None = None,
) -> int:
    return db.insert(
        conn,
        "audit_log",
        {
            "workspace_id": workspace_id,
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id),
            "details": json.dumps(details, sort_keys=True) if details else None,
            "created_at": clock.iso(),
        },
    )


def list_entries(
    conn: sqlite3.Connection,
    *,
    workspace_id: int | None = None,
    actor_id: int | None = None,
    action: str | None = None,
    since: str | None = None,
    limit: int = 100,
) -> list[AuditEntry]:
    """Newest first. ``since`` is an ISO timestamp (inclusive); no ``workspace_id`` means all."""
    where: list[str] = []
    params: list = []
    if workspace_id is not None:
        where.append("workspace_id = ?")
        params.append(workspace_id)
    if actor_id is not None:
        where.append("actor_id = ?")
        params.append(actor_id)
    if action is not None:
        where.append("action = ?")
        params.append(action)
    if since is not None:
        where.append("created_at >= ?")
        params.append(since)
    sql = f"SELECT {COLUMNS} FROM audit_log"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    return [AuditEntry.from_row(r) for r in db.fetch_all(conn, sql, params)]


def prune(conn: sqlite3.Connection, clock, keep_days: int) -> int:
    """Delete entries older than ``keep_days`` days; return how many."""
    cursor = conn.execute("DELETE FROM audit_log WHERE created_at < ?", (days_ago_iso(clock, keep_days),))
    return cursor.rowcount
