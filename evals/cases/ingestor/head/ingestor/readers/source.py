"""Streaming input: :class:`RecordSource`."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Iterator

from ..streams import drain
from .base import Cursor, ReaderOptions, detect_format, open_text
from .csv_reader import iter_csv
from .jsonl_reader import iter_jsonl

_PARSERS = {"csv": iter_csv, "jsonl": iter_jsonl}


class RecordSource(Cursor):
    """An input file opened for streaming.

    The file is opened when the source is created, so a missing or unreadable file is reported
    before any stage runs. Iterating yields the records in input order, one at a time; the source
    can be iterated only once. ``position`` (see :class:`~ingestor.readers.base.Cursor`) follows
    the reader through the file.
    """

    __slots__ = ("path", "format", "options", "_handle", "_records")

    def __init__(self, path: str | Path, fmt: str | None = None, options: ReaderOptions | None = None) -> None:
        super().__init__()
        self.path = str(path)
        self.format = detect_format(path, fmt)
        self.options = options or ReaderOptions()
        self._handle = open_text(path, self.options.encoding)
        self._records: Iterator[dict] | None = None

    def __iter__(self) -> Iterator[dict]:
        if self._records is None:
            self._records = _PARSERS[self.format](self._handle, self.path, self.options, self)
        return self._records

    def skip(self, count: int) -> int:
        """Skip the next ``count`` records; return how many were skipped (fewer at the end)."""
        return drain(itertools.islice(iter(self), count))

    def close(self) -> None:
        self._handle.close()

    def __enter__(self) -> "RecordSource":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
