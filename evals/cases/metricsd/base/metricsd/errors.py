"""Exception hierarchy.

Every error a user can cause (bad input, bad configuration, bad query) is a :class:`MetricsError`.
The CLI prints it as ``error: <message>`` and exits with status 2; anything else is a bug and is
allowed to propagate with a traceback.
"""


class MetricsError(Exception):
    """Base class of all user-facing errors."""


class ParseError(MetricsError):
    """Text (a timestamp, a duration, a sample line, a label set) could not be parsed."""


class ValidationError(MetricsError):
    """A value was parsed but is not acceptable (bad metric name, non-finite value...)."""


class ConfigError(MetricsError):
    """The configuration file is missing a key, has an unknown key or a bad value."""


class StoreError(MetricsError):
    """A data file could not be read or written."""


class QueryError(MetricsError):
    """A query is syntactically valid but cannot be evaluated."""
