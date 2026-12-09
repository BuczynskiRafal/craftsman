"""Data profiling: per-column counts, distinct values and type guesses.

``ingestor profile FILE`` prints the profile of a file; ``--sample N`` profiles only the first N
records, which is enough to get a feel for a large export.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from . import record as rec
from . import types
from .readers import ReaderOptions, read_records

_GUESS_ORDER = ("bool", "int", "float", "date", "datetime")
TOP_N = 5


@dataclass
class ColumnProfile:
    name: str
    present: int = 0
    missing: int = 0
    empty: int = 0
    values: Counter = field(default_factory=Counter)
    candidates: set = field(default_factory=lambda: set(_GUESS_ORDER))

    def observe(self, value: object) -> None:
        if rec.is_missing(value):
            self.missing += 1
            return
        self.present += 1
        if value == "":
            self.empty += 1
            return
        key = value if isinstance(value, (str, int, float, bool)) else repr(value)
        self.values[key] += 1
        for type_name in list(self.candidates):
            try:
                types.convert(type_name, value)
            except (ValueError, TypeError):
                self.candidates.discard(type_name)

    def guessed_type(self) -> str:
        if not self.values:
            return "empty"
        for type_name in _GUESS_ORDER:
            if type_name in self.candidates:
                return type_name
        return "str"

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "present": self.present,
            "missing": self.missing,
            "empty": self.empty,
            "distinct": len(self.values),
            "type": self.guessed_type(),
            "top": [[str(v), n] for v, n in self.values.most_common(TOP_N)],
        }


@dataclass
class Profile:
    records: int = 0
    columns: dict[str, ColumnProfile] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"records": self.records, "columns": [c.to_dict() for c in self.columns.values()]}

    def format_text(self) -> str:
        lines = [f"{self.records} records, {len(self.columns)} columns"]
        for column in self.columns.values():
            data = column.to_dict()
            lines.append(
                f"  {data['name']}: {data['type']}, {data['present']} present, "
                f"{data['missing']} missing, {data['distinct']} distinct"
            )
        return "\n".join(lines)


def profile_records(records: Iterable[dict]) -> Profile:
    """Profile ``records``: a column seen in some records counts as missing in the others."""
    profile = Profile()
    for record in records:
        profile.records += 1
        for name in record:
            if name not in profile.columns:
                column = ColumnProfile(name)
                column.missing = profile.records - 1
                profile.columns[name] = column
        for name, column in profile.columns.items():
            column.observe(record.get(name))
    return profile


def profile_file(
    path: str | Path,
    fmt: str | None = None,
    sample: int | None = None,
    options: ReaderOptions | None = None,
) -> Profile:
    """Profile the records of ``path``; with ``sample``, only the first ``sample`` records."""
    records = read_records(path, fmt, options)
    if sample is not None:
        records = records[:sample]
    return profile_records(records)
