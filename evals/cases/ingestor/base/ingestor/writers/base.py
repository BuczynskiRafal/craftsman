"""Shared writer helpers."""

from __future__ import annotations

import datetime as _dt
import decimal
from pathlib import Path
from typing import Any

from ..errors import ConfigError

FORMATS = ("csv", "jsonl")
COLUMN_MODES = ("first", "union")

_EXTENSIONS = {".csv": "csv", ".tsv": "csv", ".jsonl": "jsonl", ".ndjson": "jsonl", ".json": "jsonl"}


def detect_output_format(path: str | Path, explicit: str | None = None) -> str:
    """Return the output format for ``path``; ``explicit`` wins when given."""
    if explicit is not None:
        if explicit not in FORMATS:
            raise ConfigError(f"unknown output format {explicit!r} (known: {', '.join(FORMATS)})")
        return explicit
    suffix = Path(path).suffix.lower()
    if suffix in _EXTENSIONS:
        return _EXTENSIONS[suffix]
    raise ConfigError(f"cannot tell the output format of {path}; pass it explicitly")


def cell(value: Any) -> str:
    """Format one value for a CSV cell: ``None`` is empty, booleans are lower case."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return format(value, "f")
    if isinstance(value, (dict, list)):
        import json

        return json.dumps(value, sort_keys=True, default=json_default)
    return str(value)


def json_default(value: Any) -> Any:
    """``default=`` hook for json.dumps: dates as ISO text, decimals as strings."""
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, (set, frozenset)):
        return sorted(value)
    raise TypeError(f"{type(value).__name__} is not JSON serialisable")
