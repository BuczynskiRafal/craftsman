"""JSON document store.

The whole inventory lives in one JSON document::

    {
      "version": 3,
      "locations": {"MAIN": {...}},
      "items": {"AB-12": {...}},          # keys are normalize_sku() output
      "movements": [{...}, ...],          # append-only
      "audit": [{...}, ...]               # append-only
    }

Rules every writer follows (docs/ARCHITECTURE.md explains why):

1. The file is only ever replaced through :func:`atomic_write` (temp file in
   the same directory, fsync, ``os.replace``). Readers therefore always see a
   complete document and a crash leaves either the old or the new document.
2. Writers hold the store lock (``<store>.lock``) for the whole
   read-modify-write. The CLI, the nightly ``sync`` cron job and the webshop
   hook all write the same file.
3. One logical operation is one commit. :meth:`Store.transaction` gives you
   all three: it takes the lock, reads a :class:`Snapshot`, yields it and
   commits it once, atomically, if the block exits without an exception (on an
   exception nothing is written).

The single-record helpers on :class:`Store` (``get_item``, ``put_item``,
``add_movement``) read and rewrite the whole document on every call and do
*not* take the lock (the lock file is not re-entrant). They exist for test
fixtures and one-off maintenance scripts run under ``store.lock()``.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from . import config
from .clock import Clock, SystemClock
from .errors import CorruptStore, StoreBusy
from .models import AuditEntry, Item, Location, Movement

VERSION = 3


def atomic_write(path: str, text: str) -> None:
    """Replace ``path`` with ``text`` atomically (all or nothing)."""
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=".stockroom-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


class Snapshot:
    """In-memory copy of the store document."""

    def __init__(
        self,
        locations: dict[str, Location] | None = None,
        items: dict[str, Item] | None = None,
        movements: list[Movement] | None = None,
        audit: list[AuditEntry] | None = None,
    ) -> None:
        self.locations: dict[str, Location] = dict(locations or {})
        self.items: dict[str, Item] = dict(items or {})
        self.movements: list[Movement] = list(movements or [])
        self.audit: list[AuditEntry] = list(audit or [])

    # -- items -----------------------------------------------------------
    def get_item(self, sku: str) -> Item | None:
        return self.items.get(sku)

    def put_item(self, item: Item) -> None:
        self.items[item.sku] = item

    def active_items(self) -> list[Item]:
        return [item for _, item in sorted(self.items.items()) if not item.archived]

    # -- movements -------------------------------------------------------
    def add_movement(self, movement: Movement) -> None:
        self.movements.append(movement)

    def movements_for(self, sku: str) -> list[Movement]:
        return [m for m in self.movements if m.sku == sku]

    # -- serialization ---------------------------------------------------
    def to_doc(self) -> dict[str, Any]:
        return {
            "version": VERSION,
            "locations": {code: loc.to_dict() for code, loc in sorted(self.locations.items())},
            "items": {sku: item.to_dict() for sku, item in sorted(self.items.items())},
            "movements": [m.to_dict() for m in self.movements],
            "audit": [a.to_dict() for a in self.audit],
        }

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> "Snapshot":
        if not isinstance(doc, dict) or doc.get("version") != VERSION:
            raise CorruptStore(f"unsupported store version: {doc.get('version') if isinstance(doc, dict) else doc!r}")
        try:
            return cls(
                locations={k: Location.from_dict(v) for k, v in doc.get("locations", {}).items()},
                items={k: Item.from_dict(v) for k, v in doc.get("items", {}).items()},
                movements=[Movement.from_dict(m) for m in doc.get("movements", [])],
                audit=[AuditEntry.from_dict(a) for a in doc.get("audit", [])],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise CorruptStore(f"malformed store document: {exc}") from exc


def dumps(snapshot: Snapshot) -> str:
    return json.dumps(snapshot.to_doc(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


class Store:
    """Handle on one store file."""

    def __init__(
        self,
        path: str,
        *,
        clock: Clock | None = None,
        lock_timeout: float = config.DEFAULT_LOCK_TIMEOUT,
        poll_interval: float = 0.05,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.path = os.fspath(path)
        self.lock_path = self.path + ".lock"
        self.clock = clock or SystemClock()
        self.lock_timeout = lock_timeout
        self.poll_interval = poll_interval
        self._sleep = sleep

    # -- lifecycle -------------------------------------------------------
    def exists(self) -> bool:
        return os.path.exists(self.path)

    def initialize(self, locations: list[Location] | None = None) -> None:
        """Create an empty store (with the default location)."""
        if self.exists():
            return
        locs = locations or [Location(config.DEFAULT_LOCATION, config.DEFAULT_LOCATION_NAME)]
        with self.lock():
            if not self.exists():
                self._commit(Snapshot(locations={loc.code: loc for loc in locs}))

    # -- reading ---------------------------------------------------------
    def read(self) -> Snapshot:
        """Return a fresh snapshot. Readers never need the lock."""
        try:
            with open(self.path, encoding="utf-8") as fh:
                doc = json.load(fh)
        except FileNotFoundError:
            raise CorruptStore(f"store not found: {self.path} (run 'stockroom init')") from None
        except json.JSONDecodeError as exc:
            raise CorruptStore(f"store is not valid JSON: {exc}") from exc
        return Snapshot.from_doc(doc)

    # -- locking ---------------------------------------------------------
    @contextmanager
    def lock(self) -> Iterator[None]:
        """Hold the store lock; raise :class:`StoreBusy` after ``lock_timeout``."""
        deadline = time.monotonic() + max(0.0, self.lock_timeout)
        while True:
            try:
                fd = os.open(self.lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                break
            except FileExistsError:
                if time.monotonic() >= deadline:
                    raise StoreBusy(f"store is locked by another writer: {self.lock_path}") from None
                self._sleep(self.poll_interval)
        try:
            os.write(fd, str(os.getpid()).encode("ascii"))
            os.close(fd)
            yield
        finally:
            try:
                os.unlink(self.lock_path)
            except FileNotFoundError:
                pass

    @contextmanager
    def transaction(self) -> Iterator[Snapshot]:
        """Lock, read, yield the snapshot, commit once on success."""
        with self.lock():
            snapshot = self.read()
            yield snapshot
            self._commit(snapshot)

    def _commit(self, snapshot: Snapshot) -> None:
        atomic_write(self.path, dumps(snapshot))

    # -- single-record helpers (no lock, one commit per call) ------------
    def get_item(self, sku: str) -> Item | None:
        return self.read().get_item(sku)

    def put_item(self, item: Item) -> None:
        snapshot = self.read()
        snapshot.put_item(item)
        self._commit(snapshot)

    def add_movement(self, movement: Movement) -> None:
        snapshot = self.read()
        snapshot.add_movement(movement)
        self._commit(snapshot)
