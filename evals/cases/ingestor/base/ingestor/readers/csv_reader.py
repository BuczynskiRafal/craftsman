"""CSV reader."""

from __future__ import annotations

import csv
import logging
from pathlib import Path

from ..errors import ReaderError
from .base import ReaderOptions, default_delimiter, open_text

log = logging.getLogger(__name__)


def _header(fieldnames: list[str] | None, options: ReaderOptions, path: str) -> list[str]:
    names = [n.strip() if options.strip_headers else n for n in (fieldnames or [])]
    if any(not n for n in names):
        raise ReaderError("the header has an empty column name", path=path, line=1)
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ReaderError(f"duplicate column names: {', '.join(duplicates)}", path=path, line=1)
    return names


def read_csv(path: str | Path, options: ReaderOptions | None = None) -> list[dict]:
    """Read a CSV file with a header line into a list of records (all values are strings).

    A row with more or fewer cells than the header is malformed. Completely empty lines are
    ignored.
    """
    options = options or ReaderOptions()
    path = str(path)
    records: list[dict] = []
    with open_text(path, options.encoding) as handle:
        reader = csv.reader(handle, delimiter=default_delimiter(path, options))
        try:
            first = next(reader, None)
        except (csv.Error, UnicodeDecodeError) as exc:
            raise ReaderError(str(exc), path=path, line=1) from None
        if first is None:
            return records
        names = _header(first, options, path)
        while True:
            try:
                row = next(reader, None)
            except (csv.Error, UnicodeDecodeError) as exc:
                raise ReaderError(str(exc), path=path, line=reader.line_num) from None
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
            records.append(dict(zip(names, row)))
    return records
