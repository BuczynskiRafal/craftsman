"""Enrichment: add columns of a lookup table to records.

For every record the value of ``key_field`` is looked up in the table; the selected ``fields`` of
the matching row are added to the record, each name prefixed with ``prefix``. The added payload
per key is cached, so a table with expensive rows (many columns, type conversion) is only
processed once per key.

``on_missing`` decides what happens when the key is not in the table: ``"keep"`` keeps the record
unchanged, ``"null"`` adds the fields with ``None``, ``"drop"`` drops the record and ``"fail"``
raises :class:`~ingestor.errors.LookupMissError`.

A streaming run can take hours, and lookup tables are often refreshed by another job in the
meantime. With ``refresh_seconds`` set, :meth:`Enricher.stream` checks the table file at most
that often and picks up a new version of it.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Iterator, Sequence

from . import record as rec
from .cache import MISSING, LRUCache
from .errors import ConfigError, LookupMissError
from .lookup import LookupTable

ON_MISSING = ("keep", "null", "drop", "fail")


@dataclass
class EnrichStats:
    enriched: int = 0
    missing: int = 0
    dropped: int = 0
    reloads: int = 0
    missing_keys: list = field(default_factory=list)

    def note_missing(self, key: object, limit: int = 20) -> None:
        self.missing += 1
        if len(self.missing_keys) < limit and key not in self.missing_keys:
            self.missing_keys.append(key)


class Enricher:
    def __init__(
        self,
        table: LookupTable,
        key_field: str,
        fields: Sequence[str] | None = None,
        prefix: str = "",
        on_missing: str = "keep",
        cache_size: int = 1024,
        refresh_seconds: float = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if on_missing not in ON_MISSING:
            raise ConfigError(f"on_missing must be one of {ON_MISSING}, not {on_missing!r}")
        self.table = table
        self.key_field = key_field
        self.fields = list(fields) if fields else [c for c in table.columns if c != table.key_field]
        unknown = [f for f in self.fields if f not in table.columns]
        if unknown:
            raise ConfigError(f"lookup table {table.path} has no columns {unknown}")
        self.prefix = prefix
        self.on_missing = on_missing
        self._cache = LRUCache(cache_size)
        self.stats = EnrichStats()
        self.refresh_seconds = refresh_seconds
        self._clock = clock
        self._checked_at = clock()

    def payload(self, key: object) -> dict | None:
        """Return the fields to add for ``key`` (cached) or ``None`` when the key is unknown."""
        norm = rec.normalize_key(key)
        cached = self._cache.get(norm)
        if cached is not MISSING:
            return cached
        row = self.table.get(norm) if norm is not None else None
        value = None if row is None else {self.prefix + f: row.get(f) for f in self.fields}
        self._cache.put(norm, value)
        return value

    def enrich(self, record: dict) -> dict | None:
        """Return the enriched copy of ``record``, or ``None`` when it is dropped."""
        key = rec.get_path(record, self.key_field)
        payload = self.payload(key)
        new = rec.copy_record(record)
        if payload is None:
            self.stats.note_missing(key)
            if self.on_missing == "fail":
                raise LookupMissError(f"{self.key_field}={key!r} is not in {self.table.path}")
            if self.on_missing == "drop":
                self.stats.dropped += 1
                return None
            if self.on_missing == "null":
                for name in self.fields:
                    new[self.prefix + name] = None
            return new
        new.update(payload)
        self.stats.enriched += 1
        return new

    def stream(self, records: Iterable[dict]) -> Iterator[dict]:
        """Lazily enrich a stream of records; dropped records are left out."""
        for record in records:
            self._maybe_refresh()
            new = self.enrich(record)
            if new is not None:
                yield new

    def enrich_all(self, records: Iterable[dict]) -> list[dict]:
        """Enrich every record and return a list; dropped records are left out."""
        return list(self.stream(records))

    def _maybe_refresh(self) -> None:
        if not self.refresh_seconds:
            return
        now = self._clock()
        if now - self._checked_at < self.refresh_seconds:
            return
        self._checked_at = now
        if self.table.reload_if_changed():
            self.stats.reloads += 1

    def reload(self) -> None:
        """Re-read the lookup table and forget every cached payload."""
        self.table.reload()
        self._cache.clear()

    def cache_stats(self) -> dict:
        return self._cache.stats()
