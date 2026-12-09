"""Document revisions.

A revision is a full copy of title and body at a version. Revisions belong to their document and
are reached only through it: callers load (and access-check) the document first.
"""

from __future__ import annotations

import difflib
import sqlite3

from . import db
from .errors import NotFound
from .models import Revision

COLUMNS = "id, document_id, version, title, body, author_id, created_at"


def record_revision(conn: sqlite3.Connection, clock, document, author_id: int) -> int:
    return db.insert(
        conn,
        "revisions",
        {
            "document_id": document.id,
            "version": document.version,
            "title": document.title,
            "body": document.body,
            "author_id": author_id,
            "created_at": clock.iso(),
        },
    )


def list_revisions(conn: sqlite3.Connection, document_id: int) -> list[Revision]:
    """Newest first."""
    rows = db.fetch_all(
        conn, f"SELECT {COLUMNS} FROM revisions WHERE document_id = ? ORDER BY version DESC", (document_id,)
    )
    return [Revision.from_row(r) for r in rows]


def get_revision(conn: sqlite3.Connection, document_id: int, version: int) -> Revision:
    row = db.fetch_one(
        conn, f"SELECT {COLUMNS} FROM revisions WHERE document_id = ? AND version = ?", (document_id, version)
    )
    if row is None:
        raise NotFound(f"document {document_id} has no version {version}")
    return Revision.from_row(row)


def diff_stats(old: str, new: str) -> dict:
    """Lines added and removed between two bodies."""
    added = removed = 0
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith("+ "):
            added += 1
        elif line.startswith("- "):
            removed += 1
    return {"added": added, "removed": removed}
