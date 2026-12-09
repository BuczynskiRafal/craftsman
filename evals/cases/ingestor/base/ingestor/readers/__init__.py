"""Readers for CSV and JSON-lines input.

:func:`read_records` is the entry point: it detects the format from the file name (or takes it
explicitly) and returns the records of the file in input order.
"""

from __future__ import annotations

from pathlib import Path

from .base import FORMATS, ReaderOptions, detect_format, open_text
from .csv_reader import read_csv
from .jsonl_reader import read_jsonl

__all__ = ["FORMATS", "ReaderOptions", "detect_format", "open_text", "read_csv", "read_jsonl", "read_records"]

_READERS = {"csv": read_csv, "jsonl": read_jsonl}


def read_records(path: str | Path, fmt: str | None = None, options: ReaderOptions | None = None) -> list[dict]:
    """Return all records of ``path`` as a list, in input order."""
    return _READERS[detect_format(path, fmt)](path, options)
