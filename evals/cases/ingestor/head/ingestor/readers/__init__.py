"""Readers for CSV and JSON-lines input.

:func:`read_records` is the entry point: it detects the format from the file name (or takes it
explicitly) and returns the records of the file in input order. :class:`RecordSource` is the
open file behind it; use it directly when you also need the read position.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Iterator

from .base import FORMATS, Cursor, ReaderOptions, detect_format, open_text
from .csv_reader import iter_csv, read_csv
from .jsonl_reader import iter_jsonl, read_jsonl
from .source import RecordSource

__all__ = [
    "FORMATS",
    "Cursor",
    "ReaderOptions",
    "RecordSource",
    "detect_format",
    "iter_csv",
    "iter_jsonl",
    "open_text",
    "read_csv",
    "read_jsonl",
    "read_records",
]


def _closing(source: RecordSource) -> Iterator[dict]:
    with source:
        yield from source


def read_records(path: str | Path, fmt: str | None = None, options: ReaderOptions | None = None) -> Iterable[dict]:
    """Return the records of ``path`` in input order.

    The file is opened right away, so a missing file raises here; it is closed once the records
    have been read.
    """
    return _closing(RecordSource(path, fmt, options))
