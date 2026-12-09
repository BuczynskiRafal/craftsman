"""Attachments: files uploaded to a document.

The file content lives in the :class:`~docvault.storage.BlobStore`; the row keeps the workspace,
the cleaned file name, the size in bytes and the blob key. Deleting an attachment only marks the row; the blob is
removed by :func:`collect_garbage` once no row refers to it.
"""

from __future__ import annotations

import sqlite3

from . import db
from .errors import NotFound
from .models import Attachment

COLUMNS = (
    "id, workspace_id, document_id, uploader_id, filename, content_type, size, blob_key, created_at, deleted_at"
)


def add_attachment(
    conn: sqlite3.Connection,
    store,
    clock,
    workspace_id: int,
    document_id: int,
    uploader_id: int,
    filename: str,
    data: bytes,
    content_type: str = "application/octet-stream",
) -> Attachment:
    """Store ``data`` and attach it; ``filename`` must already be cleaned."""
    key = store.put(data)
    attachment_id = db.insert(
        conn,
        "attachments",
        {
            "workspace_id": workspace_id,
            "document_id": document_id,
            "uploader_id": uploader_id,
            "filename": filename,
            "content_type": content_type,
            "size": len(data),
            "blob_key": key,
            "created_at": clock.iso(),
        },
    )
    return get_attachment(conn, workspace_id, attachment_id)


def get_attachment(conn: sqlite3.Connection, workspace_id: int, attachment_id: int) -> Attachment:
    row = db.fetch_one(
        conn,
        f"SELECT {COLUMNS} FROM attachments WHERE id = ? AND workspace_id = ? AND deleted_at IS NULL",
        (attachment_id, workspace_id),
    )
    if row is None:
        raise NotFound(f"no attachment {attachment_id}")
    return Attachment.from_row(row)


def list_for_document(conn: sqlite3.Connection, workspace_id: int, document_id: int) -> list[Attachment]:
    rows = db.fetch_all(
        conn,
        f"SELECT {COLUMNS} FROM attachments WHERE workspace_id = ? AND document_id = ? AND deleted_at IS NULL"
        " ORDER BY id",
        (workspace_id, document_id),
    )
    return [Attachment.from_row(r) for r in rows]


def delete_attachment(conn: sqlite3.Connection, clock, workspace_id: int, attachment_id: int) -> Attachment:
    attachment = get_attachment(conn, workspace_id, attachment_id)
    conn.execute(
        "UPDATE attachments SET deleted_at = ? WHERE id = ? AND workspace_id = ?",
        (clock.iso(), attachment_id, workspace_id),
    )
    return attachment


def total_bytes(conn: sqlite3.Connection, workspace_id: int, uploader_id: int | None = None) -> int:
    """Bytes of live attachments in a workspace, or only those uploaded by ``uploader_id``."""
    sql = "SELECT SUM(size) FROM attachments WHERE workspace_id = ? AND deleted_at IS NULL"
    params: list = [workspace_id]
    if uploader_id is not None:
        sql += " AND uploader_id = ?"
        params.append(uploader_id)
    return db.fetch_value(conn, sql, params, default=0)


def read_data(store, attachment: Attachment) -> bytes:
    return store.read(attachment.blob_key)


def collect_garbage(conn: sqlite3.Connection, store) -> list[str]:
    """Delete blobs no attachment row refers to (deleted rows still count); return their keys."""
    referenced = {r["blob_key"] for r in db.fetch_all(conn, "SELECT DISTINCT blob_key FROM attachments")}
    removed = []
    for key in list(store.iter_keys()):
        if key not in referenced:
            store.delete(key)
            removed.append(key)
    return removed
