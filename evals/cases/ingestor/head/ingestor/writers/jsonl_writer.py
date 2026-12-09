"""JSON-lines writer."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Iterable

from ..errors import WriterError
from .base import json_default, output_handle, write_loop


def dumps(record: dict, sort_keys: bool = False) -> str:
    """Serialise one record as a single JSON line (without the newline)."""
    return json.dumps(record, ensure_ascii=False, sort_keys=sort_keys, default=json_default)


def write_jsonl(
    path: str | Path,
    records: Iterable[dict],
    sort_keys: bool = False,
    mode: str = "atomic",
    flush_every: int = 0,
    on_flush: Callable[[int], None] | None = None,
) -> int:
    """Write ``records`` to ``path``, one JSON object per line; return the number written."""
    try:
        with output_handle(path, mode) as handle:
            return write_loop(
                handle,
                records,
                lambda record: handle.write(dumps(record, sort_keys) + "\n"),
                flush_every,
                on_flush,
            )
    except OSError as exc:
        raise WriterError(f"cannot write {path}: {exc.strerror or exc}") from None
