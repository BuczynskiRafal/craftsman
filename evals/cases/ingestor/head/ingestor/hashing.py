"""Record fingerprints and dedup keys."""

from __future__ import annotations

import hashlib
import json
from typing import Iterable

from . import record as rec
from .writers.base import json_default


def fingerprint(record: dict, fields: Iterable[str] | None = None) -> str:
    """Return a stable hex digest of ``record`` (or of only ``fields``).

    Key order does not matter: ``{"a": 1, "b": 2}`` and ``{"b": 2, "a": 1}`` have the same
    fingerprint.
    """
    data = record if fields is None else rec.project(record, fields)
    text = json.dumps(data, sort_keys=True, separators=(",", ":"), default=json_default)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def key_tuple(record: dict, keys: Iterable[str]) -> tuple:
    """Return the normalized values of ``keys`` (dotted paths allowed) as a tuple."""
    return tuple(rec.normalize_key(rec.get_path(record, k)) for k in keys)
