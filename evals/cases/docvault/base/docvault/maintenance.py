"""Periodic housekeeping, run by the scheduler of the deployment (``python -m docvault.maintenance``)."""

from __future__ import annotations

import json
import sys

from . import attachments, audit, auth, documents
from .app import App
from .config import Config


def run_all(app: App) -> dict:
    """Purge old trash, old audit entries, expired sessions and unreferenced blobs."""
    purged = documents.purge_deleted(app.conn, app.clock, app.config.trash_keep_days)
    pruned = audit.prune(app.conn, app.clock, app.config.audit_keep_days)
    sessions = auth.purge_expired(app.conn, app.clock)
    blobs = attachments.collect_garbage(app.conn, app.store)
    app.cache.clear()
    return {
        "documents_purged": len(purged),
        "audit_pruned": pruned,
        "sessions_expired": sessions,
        "blobs_removed": len(blobs),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python -m docvault.maintenance CONFIG.json", file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8") as handle:
        config = Config.from_mapping(json.load(handle))
    app = App(config)
    try:
        print(json.dumps(run_all(app), sort_keys=True))
    finally:
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
