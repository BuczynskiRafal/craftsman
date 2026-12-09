"""Shared reader helpers: options, format detection and opening input files."""

from __future__ import annotations

import gzip
import io
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from ..errors import ConfigError, ReaderError

FORMATS = ("csv", "jsonl")
ON_ERROR = ("fail", "skip")

_EXTENSIONS = {
    ".csv": "csv",
    ".tsv": "csv",
    ".txt": "csv",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
    ".json": "jsonl",
}


@dataclass(frozen=True)
class ReaderOptions:
    """How to read an input file.

    ``on_error`` decides what a malformed line does: ``"fail"`` raises
    :class:`~ingestor.errors.ReaderError`, ``"skip"`` drops the line and logs a warning.
    ``delimiter`` is only used for CSV; ``None`` means a comma, or a tab for ``.tsv`` files.
    """

    encoding: str = "utf-8"
    delimiter: str | None = None
    on_error: str = "fail"
    strip_headers: bool = True

    def __post_init__(self) -> None:
        if self.on_error not in ON_ERROR:
            raise ConfigError(f"on_error must be one of {ON_ERROR}, not {self.on_error!r}")
        if self.delimiter is not None and len(self.delimiter) != 1:
            raise ConfigError(f"delimiter must be one character, not {self.delimiter!r}")


class Cursor:
    """The read position of a streaming reader.

    ``position`` is the number of lines the reader has consumed so far (0 before the first line;
    a CSV record with a quoted line break consumes several). Readers update it as they go, so
    error messages and callers can tell where in the file the stream currently is.
    """

    __slots__ = ("position",)

    def __init__(self) -> None:
        self.position = 0


def _suffixes(path: Path) -> list[str]:
    suffixes = [s.lower() for s in path.suffixes]
    if suffixes and suffixes[-1] == ".gz":
        suffixes = suffixes[:-1]
    return suffixes


def detect_format(path: str | Path, explicit: str | None = None) -> str:
    """Return ``"csv"`` or ``"jsonl"`` for ``path``; ``explicit`` wins when given."""
    if explicit is not None:
        if explicit not in FORMATS:
            raise ConfigError(f"unknown format {explicit!r} (known: {', '.join(FORMATS)})")
        return explicit
    suffixes = _suffixes(Path(path))
    if suffixes and suffixes[-1] in _EXTENSIONS:
        return _EXTENSIONS[suffixes[-1]]
    raise ConfigError(f"cannot tell the format of {path}; pass it explicitly")


def default_delimiter(path: str | Path, options: ReaderOptions) -> str:
    if options.delimiter is not None:
        return options.delimiter
    suffixes = _suffixes(Path(path))
    return "\t" if suffixes and suffixes[-1] == ".tsv" else ","


def open_text(path: str | Path, encoding: str = "utf-8") -> TextIO:
    """Open ``path`` for reading text, transparently decompressing ``.gz`` files.

    Raises :class:`~ingestor.errors.ReaderError` when the file cannot be opened. Newlines are
    passed through unchanged so that the csv module can handle quoted line breaks.
    """
    path = Path(path)
    try:
        if path.suffix.lower() == ".gz":
            return io.TextIOWrapper(gzip.open(path, "rb"), encoding=encoding, newline="")
        return open(path, encoding=encoding, newline="")
    except OSError as exc:
        raise ReaderError(exc.strerror or str(exc), path=str(path)) from None
