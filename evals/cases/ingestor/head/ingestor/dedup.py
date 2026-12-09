"""Duplicate removal.

Two records are duplicates when their key fields are equal after
:func:`ingestor.record.normalize_key`; without key fields, when all their fields are equal.

:class:`Deduplicator` works on streams. With ``keep="first"`` a record is passed on as soon as it
is seen for the first time, and only the keys seen so far are kept in memory. ``keep="last"`` can
only decide once the whole input has been read, so it holds one record per key until the input is
exhausted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Iterator, Sequence

from . import hashing
from .errors import ConfigError

KEEP = ("first", "last")
DEFAULT_KEEP = KEEP[0]


@dataclass
class DedupResult:
    records: list[dict]
    removed: int


def _key_function(keys: Sequence[str] | None):
    if keys:
        return lambda record: hashing.key_tuple(record, keys)
    return hashing.fingerprint


class Deduplicator:
    """Remove duplicates from a stream; ``removed`` counts the records dropped so far.

    Either way the output is in the order in which each key first appeared.
    """

    def __init__(self, keys: Sequence[str] | None = None, keep: str = DEFAULT_KEEP) -> None:
        if keep not in KEEP:
            raise ConfigError(f"keep must be one of {KEEP}, not {keep!r}")
        self.keys = tuple(keys or ())
        self.keep = keep
        self.removed = 0
        self._key_of = _key_function(self.keys)

    def stream(self, records: Iterable[dict]) -> Iterator[dict]:
        if self.keep == "first":
            return self._keep_first(records)
        return self._keep_last(records)

    def _keep_first(self, records: Iterable[dict]) -> Iterator[dict]:
        seen: set = set()
        for record in records:
            key = self._key_of(record)
            if key in seen:
                self.removed += 1
                continue
            seen.add(key)
            yield record

    def _keep_last(self, records: Iterable[dict]) -> Iterator[dict]:
        chosen: dict = {}
        for record in records:
            key = self._key_of(record)
            if key in chosen:
                self.removed += 1
            chosen[key] = record
        yield from chosen.values()


def deduplicate(records: Iterable[dict], keys: Sequence[str] | None = None, keep: str = DEFAULT_KEEP) -> Iterator[dict]:
    """Return a stream of ``records`` without duplicates (see :class:`Deduplicator`)."""
    return Deduplicator(keys, keep).stream(records)


def deduplicate_with_count(
    records: Iterable[dict], keys: Sequence[str] | None = None, keep: str = DEFAULT_KEEP
) -> DedupResult:
    """Like :func:`deduplicate` but return a list and how many records were removed."""
    deduplicator = Deduplicator(keys, keep)
    result = list(deduplicator.stream(records))
    return DedupResult(result, deduplicator.removed)
