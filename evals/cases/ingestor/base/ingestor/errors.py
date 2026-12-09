"""Exception hierarchy.

Every error a caller is expected to handle derives from :class:`IngestError`. The CLI turns an
``IngestError`` into a message on stderr and exit code 2; :mod:`ingestor.jobs` marks the job as
failed and leaves its input in place.
"""

from __future__ import annotations


class IngestError(Exception):
    """Base class of all ingestor errors."""


class ConfigError(IngestError):
    """A pipeline or job configuration is invalid."""


class SchemaError(IngestError):
    """A schema definition is invalid."""


class ReaderError(IngestError):
    """An input file cannot be read or contains a malformed line.

    ``line`` is the 1-based physical line number when the problem is tied to one line.
    """

    def __init__(self, message: str, path: str | None = None, line: int | None = None) -> None:
        self.path = path
        self.line = line
        where = ""
        if path is not None:
            where = f"{path}:{line}: " if line is not None else f"{path}: "
        super().__init__(f"{where}{message}")


class ValidationError(IngestError):
    """A record does not satisfy the schema and the run is configured to fail on it."""


class TransformError(IngestError):
    """A transform is misconfigured or cannot be applied to a record."""


class LookupMissError(IngestError):
    """A record's key is not in the lookup table and ``on_missing`` is ``"fail"``."""


class WriterError(IngestError):
    """An output file cannot be written."""
