"""JSON-lines writer."""

from __future__ import annotations

import json
from pathlib import Path

from ..errors import WriterError
from ..fsutil import atomic_writer
from .base import json_default


def dumps(record: dict, sort_keys: bool = False) -> str:
    """Serialise one record as a single JSON line (without the newline)."""
    return json.dumps(record, ensure_ascii=False, sort_keys=sort_keys, default=json_default)


def write_jsonl(path: str | Path, records: list[dict], sort_keys: bool = False) -> int:
    """Write ``records`` to ``path``, one JSON object per line; return the number written."""
    try:
        with atomic_writer(path) as handle:
            for record in records:
                handle.write(dumps(record, sort_keys))
                handle.write("\n")
    except OSError as exc:
        raise WriterError(f"cannot write {path}: {exc.strerror or exc}") from None
    return len(records)
