"""CSV writer."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Callable, Iterable, Sequence

from .. import record as rec
from ..errors import ConfigError, WriterError
from ..streams import peek
from .base import COLUMN_MODES, cell, output_handle, write_loop


def resolve_columns(records: list[dict], columns: Sequence[str] | str | None) -> list[str]:
    """Return the header for ``records``.

    ``columns`` is an explicit list of names, ``"first"`` (the keys of the first record, the
    default) or ``"union"`` (every key that occurs in any record, in order of first appearance).
    """
    if columns is None:
        columns = "first"
    if isinstance(columns, str):
        if columns not in COLUMN_MODES:
            raise ConfigError(f"columns must be a list or one of {COLUMN_MODES}, not {columns!r}")
        if not records:
            return []
        if columns == "first":
            return list(records[0])
        return rec.field_names(records)
    return list(columns)


def existing_header(path: str | Path, delimiter: str = ",") -> list[str] | None:
    """Return the header line of an existing CSV file, or ``None`` when there is none."""
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            return next(csv.reader(handle, delimiter=delimiter), None)
    except FileNotFoundError:
        return None


def write_csv(
    path: str | Path,
    records: Iterable[dict],
    columns: Sequence[str] | str | None = None,
    delimiter: str = ",",
    mode: str = "atomic",
    flush_every: int = 0,
    on_flush: Callable[[int], None] | None = None,
) -> int:
    """Write ``records`` to ``path`` as CSV with a header line; return the number of rows.

    Values of fields that are not in the header are dropped; header fields a record lacks are
    written as empty cells. ``columns="union"`` needs every record before the header can be
    written, so it keeps the whole input in memory. When appending to a file that already has a
    header, that header is used.
    """
    if columns is None:
        columns = "first"
    if columns == "union":
        records = list(records)
        header = resolve_columns(records, columns)
    elif isinstance(columns, str):
        resolve_columns([], columns)
        first, records = peek(records)
        header = list(first[0]) if first else []
    else:
        header = list(columns)
    write_header = True
    if mode == "append":
        existing = existing_header(path, delimiter)
        if existing:
            header, write_header = existing, False
    try:
        with output_handle(path, mode, newline="") as handle:
            writer = csv.writer(handle, delimiter=delimiter, lineterminator="\n")
            if header and write_header:
                writer.writerow(header)
            return write_loop(
                handle,
                records,
                lambda record: writer.writerow([cell(record.get(name)) for name in header]),
                flush_every,
                on_flush,
            )
    except OSError as exc:
        raise WriterError(f"cannot write {path}: {exc.strerror or exc}") from None
