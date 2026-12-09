"""Lookup tables loaded from CSV files.

A lookup table maps a normalized key (see :func:`ingestor.record.normalize_key`) to a row of the
table. Tables are loaded completely into memory; they are expected to be small compared with the
data being enriched.
"""

from __future__ import annotations

import csv
import os
import time
from pathlib import Path
from typing import Callable

from . import record as rec
from .errors import ConfigError, ReaderError
from .readers.base import open_text


class LookupTable:
    """A CSV file indexed by ``key_field``.

    When the key repeats, the last row wins (later rows are corrections of earlier ones).
    ``version`` counts how often the table has been loaded.

    Long streaming runs can pick up changes to the file with :meth:`reload_if_changed`, which
    re-reads it only when its modification time or size differ from the last load. With
    ``refresh_seconds``, :meth:`get` does that by itself, at most once per ``refresh_seconds``.
    """

    def __init__(
        self,
        path: str | Path,
        key_field: str,
        delimiter: str = ",",
        encoding: str = "utf-8",
        refresh_seconds: float = 0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.path = Path(path)
        self.key_field = key_field
        self.delimiter = delimiter
        self.encoding = encoding
        self.version = 0
        self.refresh_seconds = refresh_seconds
        self._clock = clock
        self._rows: dict[str, dict] = {}
        self._stamp: tuple[int, int] | None = None
        self.columns: list[str] = []
        self.load()
        self._checked_at = clock()

    def _file_stamp(self) -> tuple[int, int] | None:
        try:
            info = os.stat(self.path)
        except OSError:
            return None
        return (info.st_mtime_ns, info.st_size)

    def load(self) -> None:
        """(Re)read the file. On error the previously loaded rows stay in place."""
        rows: dict[str, dict] = {}
        stamp = self._file_stamp()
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
        self._stamp = stamp
        self.version += 1

    def reload(self) -> None:
        """Read the file again (alias of :meth:`load`, for readability at call sites)."""
        self.load()

    def changed(self) -> bool:
        """Return True when the file on disk differs from the loaded one."""
        stamp = self._file_stamp()
        return stamp is not None and stamp != self._stamp

    def reload_if_changed(self) -> bool:
        """Reload the table when the file changed; return True when it was reloaded."""
        if not self.changed():
            return False
        self.load()
        return True

    def _maybe_refresh(self) -> None:
        if not self.refresh_seconds:
            return
        now = self._clock()
        if now - self._checked_at < self.refresh_seconds:
            return
        self._checked_at = now
        self.reload_if_changed()

    @property
    def reloads(self) -> int:
        """How often the table was loaded again after the first load."""
        return self.version - 1

    def get(self, key: object) -> dict | None:
        """Return a copy of the row for ``key`` or ``None``."""
        self._maybe_refresh()
        row = self._rows.get(rec.normalize_key(key))
        return dict(row) if row is not None else None

    def __contains__(self, key: object) -> bool:
        return rec.normalize_key(key) in self._rows

    def __len__(self) -> int:
        return len(self._rows)
