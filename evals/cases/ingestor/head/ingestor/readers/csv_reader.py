"""CSV reader."""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Iterator, TextIO

from ..errors import ReaderError
from .base import Cursor, ReaderOptions, default_delimiter, open_text

log = logging.getLogger(__name__)


def _header(fieldnames: list[str] | None, options: ReaderOptions, path: str) -> list[str]:
    names = [n.strip() if options.strip_headers else n for n in (fieldnames or [])]
    if any(not n for n in names):
        raise ReaderError("the header has an empty column name", path=path, line=1)
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ReaderError(f"duplicate column names: {', '.join(duplicates)}", path=path, line=1)
    return names


def iter_csv(
    handle: TextIO,
    path: str,
    options: ReaderOptions | None = None,
    cursor: Cursor | None = None,
) -> Iterator[dict]:
    """Yield the records of an open CSV file with a header line (all values are strings).

    A row with more or fewer cells than the header is malformed. Completely empty lines are
    ignored. ``cursor.lineno`` is kept at the physical line number of the last line read.
    """
    options = options or ReaderOptions()
    cursor = cursor if cursor is not None else Cursor()
    reader = csv.reader(handle, delimiter=default_delimiter(path, options))
    try:
        first = next(reader, None)
    except (csv.Error, UnicodeDecodeError) as exc:
        raise ReaderError(str(exc), path=path, line=1) from None
    cursor.lineno = reader.line_num
    if first is None:
        return
    names = _header(first, options, path)
    while True:
        try:
            row = next(reader, None)
        except (csv.Error, UnicodeDecodeError) as exc:
            raise ReaderError(str(exc), path=path, line=reader.line_num) from None
        cursor.lineno = reader.line_num
        if row is None:
            break
        if not row:
            continue
        if len(row) != len(names):
            message = f"expected {len(names)} cells, found {len(row)}"
            if options.on_error == "fail":
                raise ReaderError(message, path=path, line=reader.line_num)
            log.warning("%s:%s: %s; line skipped", path, reader.line_num, message)
            continue
        yield dict(zip(names, row))


def read_csv(path: str | Path, options: ReaderOptions | None = None) -> list[dict]:
    """Read a whole CSV file into a list of records (see :func:`iter_csv`)."""
    options = options or ReaderOptions()
    with open_text(path, options.encoding) as handle:
        return list(iter_csv(handle, str(path), options))
