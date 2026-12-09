"""Explicit per-document grants.

Levels are ordered integers, so "at least" checks are plain comparisons. The owner of a document
always has :data:`OWNER`; grants give other users :data:`READ` or :data:`WRITE`. The effective level
of a user (owner, grants, visibility) is computed and cached by :mod:`docvault.access`; anything
that changes a grant must invalidate that cache (``access.invalidate_document``).
"""

from __future__ import annotations

import sqlite3

from . import db
from .models import Grant

NONE = 0
READ = 1
WRITE = 2
OWNER = 3

LEVELS = {"none": NONE, "read": READ, "write": WRITE, "owner": OWNER}
COLUMNS = "document_id, user_id, level, granted_by, created_at"


def level_name(level: int) -> str:
    for name, value in LEVELS.items():
        if value == level:
            return name
    raise ValueError(f"unknown level {level}")


def grant(conn: sqlite3.Connection, clock, document_id: int, user_id: int, level: int, granted_by: int) -> Grant:
    """Give ``user_id`` ``level`` on a document, replacing an earlier grant."""
    if level not in (READ, WRITE):
        raise ValueError("only read and write can be granted")
    conn.execute(
        "INSERT INTO grants (document_id, user_id, level, granted_by, created_at) VALUES (?, ?, ?, ?, ?)"
        " ON CONFLICT (document_id, user_id) DO UPDATE SET level = excluded.level,"
        " granted_by = excluded.granted_by, created_at = excluded.created_at",
        (document_id, user_id, level, granted_by, clock.iso()),
    )
    return get_grant(conn, document_id, user_id)


def get_grant(conn: sqlite3.Connection, document_id: int, user_id: int) -> Grant:
    row = db.fetch_one(
        conn, f"SELECT {COLUMNS} FROM grants WHERE document_id = ? AND user_id = ?", (document_id, user_id)
    )
    if row is None:
        raise LookupError(f"user {user_id} has no grant on document {document_id}")
    return Grant.from_row(row)


def revoke(conn: sqlite3.Connection, document_id: int, user_id: int) -> bool:
    cursor = conn.execute("DELETE FROM grants WHERE document_id = ? AND user_id = ?", (document_id, user_id))
    return cursor.rowcount > 0


def granted_level(conn: sqlite3.Connection, user_id: int, document_id: int) -> int:
    """The level granted explicitly to ``user_id`` on a document, :data:`NONE` without a grant."""
    return db.fetch_value(
        conn, "SELECT level FROM grants WHERE document_id = ? AND user_id = ?", (document_id, user_id), default=NONE
    )


def list_grants(conn: sqlite3.Connection, document_id: int) -> list[Grant]:
    rows = db.fetch_all(conn, f"SELECT {COLUMNS} FROM grants WHERE document_id = ? ORDER BY user_id", (document_id,))
    return [Grant.from_row(r) for r in rows]


def documents_shared_with(conn: sqlite3.Connection, user_id: int) -> list[int]:
    rows = db.fetch_all(
        conn,
        "SELECT g.document_id FROM grants g JOIN documents d ON d.id = g.document_id"
        " WHERE g.user_id = ? AND d.deleted_at IS NULL ORDER BY g.document_id",
        (user_id,),
    )
    return [r["document_id"] for r in rows]
