"""Document tags.

Tags are lower-case words (see :func:`docvault.validation.clean_tag`) and belong to the workspace
of their document. The popular-tags list is cached; :func:`set_tags` invalidates it.
"""

from __future__ import annotations

import sqlite3

from . import db

POPULAR_PREFIX = "tags:popular:"


def _popular_key(limit: int) -> str:
    return f"{POPULAR_PREFIX}{limit}"


def set_tags(conn: sqlite3.Connection, cache, workspace_id: int, document_id: int, tags: list[str]) -> list[str]:
    """Replace the tags of a document; ``tags`` must already be cleaned."""
    with db.transaction(conn):
        conn.execute("DELETE FROM tags WHERE document_id = ?", (document_id,))
        for tag in tags:
            conn.execute(
                "INSERT INTO tags (workspace_id, document_id, tag) VALUES (?, ?, ?)", (workspace_id, document_id, tag)
            )
    cache.invalidate_prefix(POPULAR_PREFIX)
    return get_tags(conn, document_id)


def get_tags(conn: sqlite3.Connection, document_id: int) -> list[str]:
    rows = db.fetch_all(conn, "SELECT tag FROM tags WHERE document_id = ? ORDER BY tag", (document_id,))
    return [r["tag"] for r in rows]


def tags_for_documents(conn: sqlite3.Connection, document_ids: list[int]) -> dict[int, list[str]]:
    result: dict[int, list[str]] = {document_id: [] for document_id in document_ids}
    if not document_ids:
        return result
    rows = db.fetch_all(
        conn,
        f"SELECT document_id, tag FROM tags WHERE document_id IN ({db.placeholders(len(document_ids))})"
        " ORDER BY tag",
        document_ids,
    )
    for row in rows:
        result[row["document_id"]].append(row["tag"])
    return result


def documents_with_tag(conn: sqlite3.Connection, workspace_id: int, tag: str) -> list[int]:
    rows = db.fetch_all(
        conn,
        "SELECT t.document_id FROM tags t JOIN documents d ON d.id = t.document_id"
        " WHERE t.workspace_id = ? AND t.tag = ? AND d.deleted_at IS NULL ORDER BY t.document_id",
        (workspace_id, tag),
    )
    return [r["document_id"] for r in rows]


def popular_tags(conn: sqlite3.Connection, cache, workspace_id: int, limit: int = 20) -> list[dict]:
    """The ``limit`` most used tags of live documents in the workspace, most used first."""
    key = _popular_key(limit)
    cached = cache.get(key)
    if cached is not None:
        return [dict(item) for item in cached]
    rows = db.fetch_all(
        conn,
        "SELECT t.tag, COUNT(*) AS uses FROM tags t JOIN documents d ON d.id = t.document_id"
        " WHERE t.workspace_id = ? AND d.deleted_at IS NULL GROUP BY t.tag ORDER BY uses DESC, t.tag LIMIT ?",
        (workspace_id, limit),
    )
    result = [{"tag": r["tag"], "uses": r["uses"]} for r in rows]
    cache.set(key, tuple(tuple(item.items()) for item in result))
    return result
