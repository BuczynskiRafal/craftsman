"""JSON-lines reader: one JSON object per line."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterator, TextIO

from ..errors import ReaderError
from .base import Cursor, ReaderOptions, open_text

log = logging.getLogger(__name__)


def parse_line(line: str, path: str, lineno: int) -> dict:
    """Parse one line into a record; raise :class:`ReaderError` when it is not a JSON object."""
    try:
        value = json.loads(line)
    except ValueError as exc:
        raise ReaderError(f"invalid JSON: {exc.msg}", path=path, line=lineno) from None
    if not isinstance(value, dict):
        raise ReaderError(f"expected a JSON object, found {type(value).__name__}", path=path, line=lineno)
    return value


def iter_jsonl(
    handle: TextIO,
    path: str,
    options: ReaderOptions | None = None,
    cursor: Cursor | None = None,
) -> Iterator[dict]:
    """Yield the records of an open JSON-lines file. Blank lines are ignored.

    ``cursor.lineno`` is kept at the physical line number of the last line read.
    """
    options = options or ReaderOptions()
    cursor = cursor if cursor is not None else Cursor()
    while True:
        try:
            line = handle.readline()
        except UnicodeDecodeError as exc:
            raise ReaderError(str(exc), path=path, line=cursor.lineno + 1) from None
        if not line:
            break
        cursor.lineno += 1
        if not line.strip():
            continue
        try:
            record = parse_line(line, path, cursor.lineno)
        except ReaderError as exc:
            if options.on_error == "fail":
                raise
            log.warning("%s; line skipped", exc)
            continue
        yield record


def read_jsonl(path: str | Path, options: ReaderOptions | None = None) -> list[dict]:
    """Read a whole JSON-lines file into a list of records (see :func:`iter_jsonl`)."""
    options = options or ReaderOptions()
    with open_text(path, options.encoding) as handle:
        return list(iter_jsonl(handle, str(path), options))
