"""Exception hierarchy for stockroom.

Every error raised on purpose by the library derives from :class:`StockroomError`
so that the CLI can turn it into a one-line message and a non-zero exit status
(see ``cli.main``). Do not raise bare ``ValueError``/``KeyError`` from library
code that a user can trigger with bad input.
"""

from __future__ import annotations


class StockroomError(Exception):
    """Base class of every expected stockroom failure."""


class ValidationError(StockroomError):
    """User supplied data is malformed (bad SKU, negative quantity, ...)."""


class NotFoundError(StockroomError):
    """A SKU or location does not exist in the store."""


class DuplicateError(StockroomError):
    """A SKU or location already exists."""


class InsufficientStock(StockroomError):
    """An issue or transfer would take a quantity below zero."""


class StoreBusy(StockroomError):
    """Another writer holds the store lock and it was not released in time."""


class CorruptStore(StockroomError):
    """The store document cannot be parsed or has an unknown version."""
