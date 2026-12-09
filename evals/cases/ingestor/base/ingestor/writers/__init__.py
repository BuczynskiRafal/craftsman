"""Writers for CSV and JSON-lines output."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from .base import COLUMN_MODES, FORMATS, cell, detect_output_format, json_default
from .csv_writer import resolve_columns, write_csv
from .jsonl_writer import dumps, write_jsonl

__all__ = [
    "COLUMN_MODES",
    "FORMATS",
    "cell",
    "detect_output_format",
    "dumps",
    "json_default",
    "resolve_columns",
    "write_csv",
    "write_jsonl",
    "write_records",
]


def write_records(
    path: str | Path,
    records: list[dict],
    fmt: str | None = None,
    columns: Sequence[str] | str | None = None,
    delimiter: str = ",",
) -> int:
    """Write ``records`` in the format of ``path`` (or ``fmt``); return the number written."""
    if detect_output_format(path, fmt) == "csv":
        return write_csv(path, records, columns=columns, delimiter=delimiter)
    return write_jsonl(path, records)
