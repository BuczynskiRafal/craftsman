"""Export attachments to bundles under the configured export root."""

from __future__ import annotations

import sqlite3

from . import attachments, bundle, storage


def document_bundle_name(document) -> str:
    return f"document-{document.id}"


def export_document(conn: sqlite3.Connection, store, document, export_root: str, *, max_bytes: int | None = None) -> dict:
    """Write the live attachments of one document to ``<export_root>/document-<id>``.

    Returns the manifest plus the bundle ``path``.
    """
    taken: set = set()
    entries = [
        bundle.Entry(bundle.unique_arcname(att.filename, taken), store.path_for(att.blob_key), att.size)
        for att in attachments.list_for_document(conn, document.id)
    ]
    dest = storage.safe_join(export_root, document_bundle_name(document))
    manifest = bundle.write_bundle(dest, entries, max_bytes=max_bytes)
    return {**manifest, "path": dest}
