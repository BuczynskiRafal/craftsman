"""Helpers for records.

A record is a plain ``dict`` that maps field names to values. Nested objects (from JSON-lines
input) are dicts as well and can be addressed with dotted paths such as ``"address.city"``.

A field is *missing* when its key is absent or its value is ``None``. Empty strings, ``0``,
``0.0`` and ``False`` are values. Every stage must use :func:`is_missing` for that decision.
"""

from __future__ import annotations

from typing import Any, Iterable

_ABSENT = object()


def is_missing(value: Any) -> bool:
    """Return True when ``value`` stands for a missing field (only ``None``)."""
    return value is None


def get_path(record: dict, path: str, default: Any = None) -> Any:
    """Return the value at the dotted ``path`` or ``default`` when any part is absent."""
    current: Any = record
    for part in path.split("."):
        if not isinstance(current, dict):
            return default
        current = current.get(part, _ABSENT)
        if current is _ABSENT:
            return default
    return current


def has_path(record: dict, path: str) -> bool:
    """Return True when the dotted ``path`` exists (even if its value is ``None``)."""
    return get_path(record, path, _ABSENT) is not _ABSENT


def set_path(record: dict, path: str, value: Any) -> None:
    """Set the value at the dotted ``path``, creating intermediate dicts as needed."""
    parts = path.split(".")
    current = record
    for part in parts[:-1]:
        nxt = current.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            current[part] = nxt
        current = nxt
    current[parts[-1]] = value


def delete_path(record: dict, path: str) -> bool:
    """Remove the dotted ``path``; return True when something was removed."""
    parts = path.split(".")
    current: Any = record
    for part in parts[:-1]:
        current = current.get(part) if isinstance(current, dict) else None
        if not isinstance(current, dict):
            return False
    if parts[-1] in current:
        del current[parts[-1]]
        return True
    return False


def copy_record(record: dict) -> dict:
    """Return a copy of ``record`` whose nested dicts and lists are copied too.

    Stages must never modify the record they were given; they work on a copy.
    """
    out = {}
    for key, value in record.items():
        if isinstance(value, dict):
            out[key] = copy_record(value)
        elif isinstance(value, list):
            out[key] = [copy_record(v) if isinstance(v, dict) else v for v in value]
        else:
            out[key] = value
    return out


def project(record: dict, fields: Iterable[str]) -> dict:
    """Return a new record with only ``fields`` (dotted paths allowed), in that order."""
    out: dict = {}
    for name in fields:
        set_path(out, name, get_path(record, name))
    return out


def normalize_key(value: Any) -> str | None:
    """Normalize a lookup or dedup key: strip, case-fold; ``None`` stays ``None``.

    Numbers are formatted without a trailing ``.0`` so that ``7`` and ``7.0`` and ``"7"`` match.
    """
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip().casefold()


def field_names(records: Iterable[dict]) -> list[str]:
    """Return the top-level field names of ``records`` in order of first appearance."""
    seen: dict[str, None] = {}
    for record in records:
        for key in record:
            seen.setdefault(key, None)
    return list(seen)
