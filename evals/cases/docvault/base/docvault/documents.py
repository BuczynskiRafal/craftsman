"""Documents repository.

Documents are soft-deleted (``deleted_at`` set) and can be restored until
:func:`purge_deleted` removes them for good. Every content change bumps ``version`` and stores a
revision (see :mod:`docvault.versions`); updates use optimistic locking with
``expected_version``.
"""

from __future__ import annotations

import sqlite3
from typing import Iterator

from . import db, textutil, versions
from .clock import days_ago_iso
from .errors import Conflict, NotFound
from .models import Document

COLUMNS = "id, slug, title, body, owner_id, visibility, version, created_at, updated_at, deleted_at"
D_COLUMNS = ", ".join(f"d.{name.strip()}" for name in COLUMNS.split(","))


def _unique_slug(conn: sqlite3.Connection, title: str, exclude_id: int | None = None) -> str:
    base = textutil.slugify(title)
    slug, n = base, 1
    while True:
        row = db.fetch_one(conn, "SELECT id FROM documents WHERE slug = ?", (slug,))
        if row is None or row["id"] == exclude_id:
            return slug
        n += 1
        slug = f"{base}-{n}"


def create_document(
    conn: sqlite3.Connection,
    clock,
    owner_id: int,
    title: str,
    body: str = "",
    visibility: str = "private",
) -> Document:
    """Create a document (version 1) and its first revision."""
    now = clock.iso()
    with db.transaction(conn):
        document_id = db.insert(
            conn,
            "documents",
            {
                "slug": _unique_slug(conn, title),
                "title": title,
                "body": body,
                "owner_id": owner_id,
                "visibility": visibility,
                "version": 1,
                "created_at": now,
                "updated_at": now,
            },
        )
        document = get_document(conn, document_id)
        versions.record_revision(conn, clock, document, owner_id)
    return document


def get_document(conn: sqlite3.Connection, document_id: int, *, include_deleted: bool = False) -> Document:
    row = db.fetch_one(conn, f"SELECT {COLUMNS} FROM documents WHERE id = ?", (document_id,))
    if row is None or (row["deleted_at"] is not None and not include_deleted):
        raise NotFound(f"no document {document_id}")
    return Document.from_row(row)


def find_by_slug(conn: sqlite3.Connection, slug: str) -> Document:
    row = db.fetch_one(
        conn,
        f"SELECT {COLUMNS} FROM documents WHERE slug = ? AND deleted_at IS NULL",
        (slug.lower(),),
    )
    if row is None:
        raise NotFound(f"no document {slug!r}")
    return Document.from_row(row)


def update_document(
    conn: sqlite3.Connection,
    clock,
    document_id: int,
    editor_id: int,
    *,
    expected_version: int,
    title: str | None = None,
    body: str | None = None,
    visibility: str | None = None,
) -> Document:
    """Change title, body and/or visibility; raise Conflict if the version moved on."""
    with db.transaction(conn):
        current = get_document(conn, document_id)
        if current.version != expected_version:
            raise Conflict(
                f"document {document_id} is at version {current.version}",
                current_version=current.version,
            )
        new_title = current.title if title is None else title
        new_body = current.body if body is None else body
        new_visibility = current.visibility if visibility is None else visibility
        content_changed = (new_title, new_body) != (current.title, current.body)
        new_version = current.version + 1 if content_changed else current.version
        slug = _unique_slug(conn, new_title, exclude_id=document_id) if new_title != current.title else current.slug
        conn.execute(
            "UPDATE documents SET title = ?, body = ?, visibility = ?, slug = ?, version = ?, updated_at = ?"
            " WHERE id = ?",
            (new_title, new_body, new_visibility, slug, new_version, clock.iso(), document_id),
        )
        updated = get_document(conn, document_id)
        if content_changed:
            versions.record_revision(conn, clock, updated, editor_id)
    return updated


def delete_document(conn: sqlite3.Connection, clock, document_id: int) -> Document:
    document = get_document(conn, document_id)
    conn.execute("UPDATE documents SET deleted_at = ? WHERE id = ?", (clock.iso(), document_id))
    return document


def restore_document(conn: sqlite3.Connection, clock, document_id: int) -> Document:
    document = get_document(conn, document_id, include_deleted=True)
    if document.deleted_at is None:
        return document
    conn.execute("UPDATE documents SET deleted_at = NULL, updated_at = ? WHERE id = ?", (clock.iso(), document_id))
    return get_document(conn, document_id)


def list_documents(
    conn: sqlite3.Connection,
    *,
    owner_id: int | None = None,
    include_deleted: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[Document]:
    """Documents in id order (oldest first)."""
    where, params = _filters(owner_id, include_deleted)
    sql = f"SELECT {COLUMNS} FROM documents{where} ORDER BY id LIMIT ? OFFSET ?"
    return [Document.from_row(r) for r in db.fetch_all(conn, sql, [*params, limit, offset])]


def iter_documents(conn: sqlite3.Connection, *, include_deleted: bool = False) -> Iterator[Document]:
    """Every document, oldest first, without loading them all at once."""
    where, params = _filters(None, include_deleted)
    for row in conn.execute(f"SELECT {COLUMNS} FROM documents{where} ORDER BY id", params):
        yield Document.from_row(row)


def count_documents(conn: sqlite3.Connection, *, owner_id: int | None = None) -> int:
    where, params = _filters(owner_id, False)
    return db.fetch_value(conn, f"SELECT COUNT(*) FROM documents{where}", params, default=0)


def _filters(owner_id: int | None, include_deleted: bool) -> tuple[str, list]:
    clauses: list[str] = []
    params: list = []
    if owner_id is not None:
        clauses.append("owner_id = ?")
        params.append(owner_id)
    if not include_deleted:
        clauses.append("deleted_at IS NULL")
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), params


def purge_deleted(conn: sqlite3.Connection, clock, older_than_days: int) -> list[int]:
    """Remove documents soft-deleted more than ``older_than_days`` ago; return their ids."""
    cutoff = days_ago_iso(clock, older_than_days)
    with db.transaction(conn):
        ids = [
            r["id"]
            for r in db.fetch_all(
                conn, "SELECT id FROM documents WHERE deleted_at IS NOT NULL AND deleted_at < ?", (cutoff,)
            )
        ]
        for document_id in ids:
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    return ids
