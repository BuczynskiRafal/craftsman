"""Parsing and formatting of timestamps and durations.

Conventions (CONTRIBUTING.md, "Time"):

* a timestamp is a float number of seconds since the Unix epoch;
* a duration is a float number of seconds;
* text shown to people uses the local time of the machine, ``YYYY-MM-DD HH:MM:SS``.

Every parser here raises :class:`~metricsd.errors.ParseError` on bad input, never a bare
``ValueError``: callers rely on catching ``ParseError`` only.
"""

from __future__ import annotations

import math
import re
import time
from datetime import datetime

from .errors import ParseError

DISPLAY_FORMAT = "%Y-%m-%d %H:%M:%S"

_UNITS = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0, "d": 86400.0, "w": 604800.0}
_PART_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h|d|w)")
_FORMAT_UNITS = (("w", 604800), ("d", 86400), ("h", 3600), ("m", 60), ("s", 1))
_TIMESTAMP_FORMATS = (
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)
_RELATIVE_RE = re.compile(r"now\s*(?:([+-])\s*(\S+))?")


def parse_duration(text: str) -> float:
    """Parse ``"90s"``, ``"5m"``, ``"1h30m"``, ``"250ms"`` or a bare number into seconds."""
    text = text.strip()
    if not text:
        raise ParseError("empty duration")
    try:
        value = float(text)
    except ValueError:
        pass
    else:
        if not math.isfinite(value) or value < 0:
            raise ParseError(f"bad duration: {text!r}")
        return value
    pos = 0
    total = 0.0
    for match in _PART_RE.finditer(text):
        if match.start() != pos:
            raise ParseError(f"bad duration: {text!r}")
        total += float(match.group(1)) * _UNITS[match.group(2)]
        pos = match.end()
    if pos == 0 or pos != len(text):
        raise ParseError(f"bad duration: {text!r}")
    return total


def format_duration(seconds: float) -> str:
    """Short text for a duration: ``5400`` -> ``"1h30m"``, ``0.25`` -> ``"250ms"``, ``0`` -> ``"0s"``.

    Whole seconds are shown without fractions; this is the inverse of :func:`parse_duration` for
    every duration that is a whole number of seconds or less than a second.
    """
    if seconds < 0:
        raise ValueError("negative duration")
    if 0 < seconds < 1:
        return f"{round(seconds * 1000)}ms"
    rest = int(round(seconds))
    parts = []
    for unit, size in _FORMAT_UNITS:
        if rest >= size:
            count, rest = divmod(rest, size)
            parts.append(f"{count}{unit}")
    return "".join(parts) or "0s"


def parse_timestamp(text: str) -> float:
    """Parse a timestamp into seconds since the epoch.

    Accepted: a number of seconds (``"1709294400"``, ``"1709294400.5"``) or a local date and time
    (``"2024-03-01 12:00:00"``, ``"2024-03-01T12:00"``, ``"2024-03-01"``).
    """
    text = text.strip()
    if not text:
        raise ParseError("empty timestamp")
    try:
        value = float(text)
    except ValueError:
        pass
    else:
        if not math.isfinite(value):
            raise ParseError(f"bad timestamp: {text!r}")
        return value
    for fmt in _TIMESTAMP_FORMATS:
        try:
            return time.mktime(time.strptime(text, fmt))
        except ValueError:
            continue
    raise ParseError(f"bad timestamp: {text!r}")


def parse_time_arg(text: str, now: float) -> float:
    """Parse a command line time: ``now``, ``now-1h``, ``now+5m`` or anything :func:`parse_timestamp` takes."""
    match = _RELATIVE_RE.fullmatch(text.strip())
    if match is None:
        return parse_timestamp(text)
    sign, amount = match.groups()
    if sign is None:
        return now
    delta = parse_duration(amount)
    return now - delta if sign == "-" else now + delta


def to_datetime(ts: float) -> datetime:
    """The local (naive) datetime of a timestamp."""
    return datetime.fromtimestamp(ts)


def format_timestamp(ts: float) -> str:
    """``YYYY-MM-DD HH:MM:SS`` in local time."""
    return to_datetime(ts).strftime(DISPLAY_FORMAT)
