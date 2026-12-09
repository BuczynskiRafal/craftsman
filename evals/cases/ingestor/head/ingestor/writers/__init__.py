"""Writers for CSV and JSON-lines output."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable, Sequence

from .base import COLUMN_MODES, FORMATS, WRITE_MODES, cell, detect_output_format, json_default, output_handle
from .csv_writer import existing_header, resolve_columns, write_csv
from .jsonl_writer import dumps, write_jsonl

__all__ = [
    "COLUMN_MODES",
    "FORMATS",
    "WRITE_MODES",
    "cell",
    "detect_output_format",
    "dumps",
    "existing_header",
    "json_default",
    "output_handle",
    "resolve_columns",
    "write_csv",
    "write_jsonl",
    "write_records",
]


def write_records(
    path: str | Path,
    records: Iterable[dict],
    fmt: str | None = None,
    columns: Sequence[str] | str | None = None,
    delimiter: str = ",",
    mode: str = "atomic",
    flush_every: int = 0,
    on_flush: Callable[[int], None] | None = None,
) -> int:
    """Write ``records`` in the format of ``path`` (or ``fmt``); return the number written."""
    if detect_output_format(path, fmt) == "csv":
        return write_csv(
            path, records, columns=columns, delimiter=delimiter, mode=mode, flush_every=flush_every, on_flush=on_flush
        )
    return write_jsonl(path, records, mode=mode, flush_every=flush_every, on_flush=on_flush)
