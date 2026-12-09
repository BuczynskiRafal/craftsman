"""Document permission levels: explicit grants and workspace roles.

Levels are ordered integers, so "at least" checks are plain comparisons. The owner of a document
always has :data:`OWNER`; grants give other members :data:`READ` or :data:`WRITE`, and the
member's workspace role adjusts that (see :func:`role_level`). The effective level of a user
(owner, grants, role, visibility) is computed and cached by :mod:`docvault.access`; anything that
changes one of these inputs must invalidate that cache (``access.invalidate_document`` or
``access.invalidate_user``).
"""

from __future__ import annotations

import sqlite3

from . import db
from .models import Grant
from .roles import ADMIN, OWNER_ROLE, VIEWER

NONE = 0
READ = 1
WRITE = 2
OWNER = 3

LEVELS = {"none": NONE, "read": READ, "write": WRITE, "owner": OWNER}
COLUMNS = "workspace_id, document_id, user_id, level, granted_by, created_at"


def level_name(level: int) -> str:
    for name, value in LEVELS.items():
        if value == level:
            return name
    raise ValueError(f"unknown level {level}")


def role_level(role: str | None, granted: int) -> int:
    """The level a member with ``role`` and an explicit grant of ``granted`` has on a document.

    ``role`` None means the user is not a member of the document's workspace: no access at all,
    whatever grants are left over. Admins and owners of the workspace manage every document in it;
    a viewer never gets more than :data:`READ`.
    """
    if role is None:
        return NONE
    if role in (ADMIN, OWNER_ROLE):
        return OWNER
    if role == VIEWER:
        return min(granted, READ)
    return granted


def grant(
    conn: sqlite3.Connection,
    clock,
    workspace_id: int,
    document_id: int,
    user_id: int,
    level: int,
    granted_by: int,
) -> Grant:
    """Give ``user_id`` ``level`` on a document, replacing an earlier grant."""
    if level not in (READ, WRITE):
        raise ValueError("only read and write can be granted")
    conn.execute(
        "INSERT INTO grants (workspace_id, document_id, user_id, level, granted_by, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?)"
        " ON CONFLICT (document_id, user_id) DO UPDATE SET level = excluded.level,"
        " granted_by = excluded.granted_by, created_at = excluded.created_at",
        (workspace_id, document_id, user_id, level, granted_by, clock.iso()),
    )
    return get_grant(conn, document_id, user_id)


def get_grant(conn: sqlite3.Connection, document_id: int, user_id: int) -> Grant:
    row = db.fetch_one(
        conn, f"SELECT {COLUMNS} FROM grants WHERE document_id = ? AND user_id = ?", (document_id, user_id)
    )
    if row is None:
        raise LookupError(f"user {user_id} has no grant on document {document_id}")
    return Grant.from_row(row)


def revoke(conn: sqlite3.Connection, workspace_id: int, document_id: int, user_id: int) -> bool:
    cursor = conn.execute(
        "DELETE FROM grants WHERE workspace_id = ? AND document_id = ? AND user_id = ?",
        (workspace_id, document_id, user_id),
    )
    return cursor.rowcount > 0


def granted_level(conn: sqlite3.Connection, user_id: int, document_id: int) -> int:
    """The level of ``user_id`` on a document from its grant and its role in the document's workspace.

    :data:`NONE` for a user who is not a member of that workspace.
    """
    row = db.fetch_one(
        conn,
        "SELECT m.role, g.level FROM documents d"
        " LEFT JOIN memberships m ON m.workspace_id = d.workspace_id AND m.user_id = ?"
        " LEFT JOIN grants g ON g.document_id = d.id AND g.user_id = ?"
        " WHERE d.id = ?",
        (user_id, user_id, document_id),
    )
    if row is None:
        return NONE
    return role_level(row["role"], row["level"] or NONE)


def list_grants(conn: sqlite3.Connection, workspace_id: int, document_id: int) -> list[Grant]:
    rows = db.fetch_all(
        conn,
        f"SELECT {COLUMNS} FROM grants WHERE workspace_id = ? AND document_id = ? ORDER BY user_id",
        (workspace_id, document_id),
    )
    return [Grant.from_row(r) for r in rows]


def documents_shared_with(conn: sqlite3.Connection, workspace_id: int, user_id: int) -> list[int]:
    rows = db.fetch_all(
        conn,
        "SELECT g.document_id FROM grants g JOIN documents d ON d.id = g.document_id"
        " WHERE g.workspace_id = ? AND g.user_id = ? AND d.deleted_at IS NULL ORDER BY g.document_id",
        (workspace_id, user_id),
    )
    return [r["document_id"] for r in rows]
