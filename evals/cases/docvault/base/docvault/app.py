"""The application object: owns the connection, the cache and the blob store, dispatches requests.

A request is a dict::

    {"method": "GET", "path": "/docs/3", "headers": {"Authorization": "Bearer ..."},
     "query": {"q": "..."}, "body": {...}}

and a response is ``{"status": int, "body": ...}``.
"""

from __future__ import annotations

import logging

from . import db, router, schema
from .cache import TTLCache
from .clock import SystemClock
from .config import Config
from .errors import DocVaultError
from .storage import BlobStore

log = logging.getLogger("docvault")


class App:
    def __init__(self, config: Config, clock=None) -> None:
        self.config = config
        self.clock = clock or SystemClock()
        self.conn = db.connect(config.db_path)
        schema.migrate(self.conn)
        self.cache = TTLCache(self.clock, ttl=config.cache_ttl)
        self.store = BlobStore(config.storage_root)

    def handle(self, request: dict) -> dict:
        method = str(request.get("method", "GET")).upper()
        path = str(request.get("path", "/"))
        try:
            handler, params = router.match(method, path)
            return handler(self, request, **params)
        except DocVaultError as exc:
            return {"status": exc.status, "body": exc.to_body()}
        except Exception:  # noqa: BLE001 - the front end must always get a response
            log.exception("unhandled error for %s %s", method, path)
            return {"status": 500, "body": {"error": "internal", "message": "internal error"}}

    def close(self) -> None:
        self.conn.close()
