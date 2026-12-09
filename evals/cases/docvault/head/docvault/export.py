"""Export attachments to bundles under the configured export root."""

from __future__ import annotations

import itertools
import sqlite3

from . import attachments, bundle, documents, storage


def document_bundle_name(document) -> str:
    return f"document-{document.id}"


def workspace_bundle_name(workspace) -> str:
    return f"workspace-{workspace.slug}"


def export_document(conn: sqlite3.Connection, store, document, export_root: str, *, max_bytes: int | None = None) -> dict:
    """Write the live attachments of one document to ``<export_root>/document-<id>``.

    Returns the manifest plus the bundle ``path``.
    """
    taken: set = set()
    entries = [
        bundle.Entry(bundle.unique_arcname(att.filename, taken), store.path_for(att.blob_key), att.size)
        for att in attachments.list_for_document(conn, document.workspace_id, document.id)
    ]
    dest = storage.safe_join(export_root, document_bundle_name(document))
    manifest = bundle.write_bundle(dest, entries, max_bytes=max_bytes)
    return {**manifest, "path": dest}


def export_workspace(
    conn: sqlite3.Connection, store, workspace, export_root: str, *, max_bytes: int | None = None
) -> dict:
    """Write the live attachments of every live document of a workspace to one bundle.

    The bundle is ``<export_root>/workspace-<slug>``, with one folder per document that has
    attachments, named after the document's title (see :func:`folder_name`).
    """
    folders: set = set()
    per_document = (
        _document_entries(conn, store, document, folders) for document in documents.iter_documents(conn, workspace.id)
    )
    dest = storage.safe_join(export_root, workspace_bundle_name(workspace))
    manifest = bundle.write_bundle(dest, itertools.chain.from_iterable(per_document), max_bytes=max_bytes)
    return {**manifest, "path": dest}


def folder_name(title: str) -> str:
    """The folder of a document inside a workspace bundle: its title without leading dots,
    slashes and spaces, so that the folder is neither hidden nor absolute."""
    return title.lstrip("./\\ ") or "untitled"


def _document_entries(conn: sqlite3.Connection, store, document, folders: set) -> list[bundle.Entry]:
    items = attachments.list_for_document(conn, document.workspace_id, document.id)
    if not items:
        return []
    folder = bundle.unique_arcname(folder_name(document.title), folders)
    taken: set = set()
    return [
        bundle.Entry(f"{folder}/{bundle.unique_arcname(att.filename, taken)}", store.path_for(att.blob_key), att.size)
        for att in items
    ]
