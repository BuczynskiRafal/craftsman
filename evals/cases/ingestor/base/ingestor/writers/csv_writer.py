"""CSV writer."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Sequence

from .. import record as rec
from ..errors import ConfigError, WriterError
from ..fsutil import atomic_writer
from .base import COLUMN_MODES, cell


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


def write_csv(
    path: str | Path,
    records: list[dict],
    columns: Sequence[str] | str | None = None,
    delimiter: str = ",",
) -> int:
    """Write ``records`` to ``path`` as CSV with a header line; return the number of rows.

    Values of fields that are not in the header are dropped; header fields a record lacks are
    written as empty cells.
    """
    header = resolve_columns(records, columns)
    try:
        with atomic_writer(path, newline="") as handle:
            writer = csv.writer(handle, delimiter=delimiter, lineterminator="\n")
            if header:
                writer.writerow(header)
            for record in records:
                writer.writerow([cell(record.get(name)) for name in header])
    except OSError as exc:
        raise WriterError(f"cannot write {path}: {exc.strerror or exc}") from None
    return len(records)
