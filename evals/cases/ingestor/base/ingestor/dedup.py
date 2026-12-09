"""Duplicate removal.

Two records are duplicates when their key fields are equal after
:func:`ingestor.record.normalize_key`; without key fields, when all their fields are equal.
Input order is meaningful (a later record is newer), so by default the last occurrence wins.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from . import hashing
from .errors import ConfigError

KEEP = ("first", "last")


@dataclass
class DedupResult:
    records: list[dict]
    removed: int


def _key_function(keys: Sequence[str] | None):
    if keys:
        return lambda record: hashing.key_tuple(record, keys)
    return hashing.fingerprint


def deduplicate(records: list[dict], keys: Sequence[str] | None = None, keep: str = "last") -> list[dict]:
    """Return ``records`` without duplicates.

    ``keep="last"`` (the default) keeps the last record of each key, ``keep="first"`` the first.
    Either way the result is in the order in which each key first appeared.
    """
    return deduplicate_with_count(records, keys, keep).records


def deduplicate_with_count(records: list[dict], keys: Sequence[str] | None = None, keep: str = "last") -> DedupResult:
    """Like :func:`deduplicate` but also report how many records were removed."""
    if keep not in KEEP:
        raise ConfigError(f"keep must be one of {KEEP}, not {keep!r}")
    key_of = _key_function(keys)
    chosen: dict = {}
    for record in records:
        key = key_of(record)
        if key not in chosen or keep == "last":
            chosen[key] = record
    result = list(chosen.values())
    return DedupResult(result, len(records) - len(result))
