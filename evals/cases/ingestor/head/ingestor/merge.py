"""Apply an incremental export (a *delta*) onto a full export (a *snapshot*).

Both files contain records identified by ``keys``. A record in the delta replaces the snapshot
record with the same key; a delta record whose ``tombstone`` field is true deletes the key. The
result keeps the snapshot order, with new keys appended in delta order.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Sequence

from . import types
from .dedup import deduplicate
from .errors import ConfigError
from .readers import ReaderOptions, read_records
from .writers import write_records

DEFAULT_TOMBSTONE = "_deleted"


def _is_tombstone(record: dict, field: str) -> bool:
    value = record.get(field)
    if value is None or value == "":
        return False
    try:
        return types.convert("bool", value)
    except ValueError:
        return False


def apply_delta(
    snapshot: Iterable[dict],
    delta: Iterable[dict],
    keys: Sequence[str],
    tombstone: str = DEFAULT_TOMBSTONE,
) -> list[dict]:
    """Return the snapshot with the delta applied (see the module docstring)."""
    if not keys:
        raise ConfigError("merge needs at least one key field")
    combined = list(snapshot)
    combined.extend(delta)
    merged = deduplicate(combined, keys)
    out = []
    for record in merged:
        if _is_tombstone(record, tombstone):
            continue
        record = dict(record)
        record.pop(tombstone, None)
        out.append(record)
    return out


def merge_files(
    snapshot_path: str | Path,
    delta_path: str | Path,
    out_path: str | Path,
    keys: Sequence[str],
    fmt: str | None = None,
    options: ReaderOptions | None = None,
    tombstone: str = DEFAULT_TOMBSTONE,
) -> int:
    """Merge two files into ``out_path``; return the number of records written."""
    snapshot = read_records(snapshot_path, fmt, options)
    delta = read_records(delta_path, fmt, options)
    merged = apply_delta(snapshot, delta, keys, tombstone)
    return write_records(out_path, merged, columns="union")
