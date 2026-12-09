"""Shared writer helpers.

Writers take any iterable of records and write them one at a time. ``mode`` decides how the
output file is opened:

- ``"atomic"`` (the default) writes to a temporary file that replaces the target when the stream
  is finished, so a failed run leaves no partial file behind;
- ``"write"`` truncates the target and writes in place;
- ``"append"`` appends to the target.

Checkpointed runs use ``"write"`` and ``"append"``: their output must be on disk under its real
name before a checkpoint can refer to it, which a temporary file that is deleted on failure would
not allow. With ``flush_every=N`` the writer flushes and syncs the file after every N records and
then calls ``on_flush(count)``.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import decimal
import os
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, TextIO

from ..errors import ConfigError
from ..fsutil import atomic_writer, ensure_parent

FORMATS = ("csv", "jsonl")
COLUMN_MODES = ("first", "union")
WRITE_MODES = ("atomic", "write", "append")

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


@contextlib.contextmanager
def output_handle(path: str | Path, mode: str = "atomic", newline: str | None = None) -> Iterator[TextIO]:
    """Open ``path`` for writing according to ``mode`` (see the module docstring)."""
    if mode not in WRITE_MODES:
        raise ConfigError(f"write mode must be one of {WRITE_MODES}, not {mode!r}")
    if mode == "atomic":
        with atomic_writer(path, newline=newline) as handle:
            yield handle
        return
    ensure_parent(path)
    with open(path, "a" if mode == "append" else "w", encoding="utf-8", newline=newline) as handle:
        yield handle


def write_loop(
    handle: TextIO,
    records: Iterable[dict],
    write_one: Callable[[dict], None],
    flush_every: int = 0,
    on_flush: Callable[[int], None] | None = None,
) -> int:
    """Write every record with ``write_one``; flush every ``flush_every`` records; return the count."""
    count = 0
    for record in records:
        write_one(record)
        count += 1
        if flush_every and count % flush_every == 0:
            handle.flush()
            os.fsync(handle.fileno())
            if on_flush is not None:
                on_flush(count)
    return count
