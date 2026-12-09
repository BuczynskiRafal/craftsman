"""Lookup tables loaded from CSV files.

A lookup table maps a normalized key (see :func:`ingestor.record.normalize_key`) to a row of the
table. Tables are loaded completely into memory; they are expected to be small compared with the
data being enriched.
"""

from __future__ import annotations

import csv
from pathlib import Path

from . import record as rec
from .errors import ConfigError, ReaderError
from .readers.base import open_text


class LookupTable:
    """A CSV file indexed by ``key_field``.

    When the key repeats, the last row wins (later rows are corrections of earlier ones).
    ``version`` counts how often the table has been loaded.
    """

    def __init__(self, path: str | Path, key_field: str, delimiter: str = ",", encoding: str = "utf-8") -> None:
        self.path = Path(path)
        self.key_field = key_field
        self.delimiter = delimiter
        self.encoding = encoding
        self.version = 0
        self._rows: dict[str, dict] = {}
        self.columns: list[str] = []
        self.load()

    def load(self) -> None:
        """(Re)read the file. On error the previously loaded rows stay in place."""
        rows: dict[str, dict] = {}
        with open_text(self.path, self.encoding) as handle:
            reader = csv.DictReader(handle, delimiter=self.delimiter)
            columns = [c.strip() for c in reader.fieldnames or []]
            if self.key_field not in columns:
                raise ConfigError(f"lookup table {self.path} has no column {self.key_field!r}")
            try:
                for row in reader:
                    clean = {k.strip(): v for k, v in row.items() if k is not None}
                    key = rec.normalize_key(clean.get(self.key_field))
                    if key:
                        rows[key] = clean
            except csv.Error as exc:
                raise ReaderError(str(exc), path=str(self.path), line=reader.line_num) from None
        self._rows = rows
        self.columns = columns
        self.version += 1

    def reload(self) -> None:
        """Read the file again (alias of :meth:`load`, for readability at call sites)."""
        self.load()

    def get(self, key: object) -> dict | None:
        """Return a copy of the row for ``key`` or ``None``."""
        row = self._rows.get(rec.normalize_key(key))
        return dict(row) if row is not None else None

    def __contains__(self, key: object) -> bool:
        return rec.normalize_key(key) in self._rows

    def __len__(self) -> int:
        return len(self._rows)
