"""JSON-lines reader: one JSON object per line."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from ..errors import ReaderError
from .base import ReaderOptions, open_text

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


def read_jsonl(path: str | Path, options: ReaderOptions | None = None) -> list[dict]:
    """Read a JSON-lines file into a list of records. Blank lines are ignored."""
    options = options or ReaderOptions()
    path = str(path)
    records: list[dict] = []
    with open_text(path, options.encoding) as handle:
        lineno = 0
        while True:
            try:
                line = handle.readline()
            except UnicodeDecodeError as exc:
                raise ReaderError(str(exc), path=path, line=lineno + 1) from None
            if not line:
                break
            lineno += 1
            if not line.strip():
                continue
            try:
                records.append(parse_line(line, path, lineno))
            except ReaderError as exc:
                if options.on_error == "fail":
                    raise
                log.warning("%s; line skipped", exc)
    return records
