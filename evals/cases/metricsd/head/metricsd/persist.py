"""Saving and loading the store.

The data file is JSON::

    {"version": 2, "saved_at": 1709294400000,
     "series": [{"name": "cpu", "labels": {"host": "a"}, "points": [[1709294340000, 0.5], ...]}]}

Timestamps are integer milliseconds since the epoch. Version 1 files, written before timestamps
were milliseconds, hold float seconds; they are still read and are converted on load (the next
save writes version 2). Files are written atomically (temporary file in the same directory,
fsync, ``os.replace``), so a crash while saving leaves the previous file intact.
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict, Optional

from .errors import StoreError
from .model import format_key, series_key
from .store import SeriesStore
from .timeutil import MS_PER_SECOND

FORMAT_VERSION = 2
READABLE_VERSIONS = (1, 2)


def atomic_write_text(path: str, text: str) -> None:
    """Write ``text`` to ``path`` so that readers see either the old or the new content."""
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def to_document(store: SeriesStore, saved_at: Optional[int] = None) -> Dict[str, Any]:
    series = []
    for key, points in store.dump():
        series.append({"name": key[0], "labels": dict(key[1]), "points": [[ts, v] for ts, v in points]})
    return {"version": FORMAT_VERSION, "saved_at": saved_at, "series": series}


def from_document(doc: Any) -> SeriesStore:
    if not isinstance(doc, dict) or "series" not in doc:
        raise StoreError("data file is not a metricsd document")
    version = doc.get("version")
    if version not in READABLE_VERSIONS:
        raise StoreError(f"unsupported data file version: {version!r}")
    scale = MS_PER_SECOND if version == 1 else 1
    store = SeriesStore()
    for entry in doc["series"]:
        try:
            key = series_key(entry["name"], entry.get("labels") or {})
            points = [(int(round(float(ts) * scale)), float(value)) for ts, value in entry["points"]]
        except (KeyError, TypeError, ValueError) as exc:
            raise StoreError(f"bad series entry in data file: {exc}") from None
        store.extend(key, points)
    return store


def save(store: SeriesStore, path: str, saved_at: Optional[int] = None) -> None:
    try:
        atomic_write_text(path, json.dumps(to_document(store, saved_at), separators=(",", ":")))
    except OSError as exc:
        raise StoreError(f"cannot write {path}: {exc}") from None


def load(path: str) -> SeriesStore:
    """Load a data file; a file that does not exist yet gives an empty store."""
    try:
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
    except FileNotFoundError:
        return SeriesStore()
    except (OSError, ValueError) as exc:
        raise StoreError(f"cannot read {path}: {exc}") from None
    return from_document(doc)


def describe(store: SeriesStore) -> str:
    """One line per series, for debugging."""
    return "\n".join(f"{format_key(key)} {len(points)} points" for key, points in store.dump())
