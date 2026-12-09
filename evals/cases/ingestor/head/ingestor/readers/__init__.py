"""Readers for CSV and JSON-lines input.

:func:`read_records` is the entry point: it detects the format from the file name (or takes it
explicitly) and yields the records of the file in input order, one at a time. Use
:class:`RecordSource` when you also need the read position, and :func:`read_csv` or
:func:`read_jsonl` when you really want the whole file as a list.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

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


def read_records(path: str | Path, fmt: str | None = None, options: ReaderOptions | None = None) -> Iterator[dict]:
    """Yield the records of ``path`` in input order; the file is closed when the stream ends.

    The file is opened immediately, so a missing file raises here and not on the first record.
    """
    return _closing(RecordSource(path, fmt, options))
