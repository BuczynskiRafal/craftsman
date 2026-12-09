"""Parsing and formatting of timestamps and durations.

Conventions (CONTRIBUTING.md, "Time"):

* a timestamp is an ``int`` number of milliseconds since the Unix epoch, in UTC;
* a duration is an ``int`` number of milliseconds;
* text shown to people is ISO 8601 in UTC, ``2024-03-01T12:00:00Z`` (``...:00.250Z`` when the
  milliseconds are not zero).

Every parser here raises :class:`~metricsd.errors.ParseError` on bad input, never a bare
``ValueError``: callers rely on catching ``ParseError`` only.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from .errors import ParseError

MS_PER_SECOND = 1000
MS_PER_MINUTE = 60 * MS_PER_SECOND
MS_PER_HOUR = 60 * MS_PER_MINUTE
MS_PER_DAY = 24 * MS_PER_HOUR
MS_PER_WEEK = 7 * MS_PER_DAY

# Numbers below this are seconds, larger ones milliseconds (10**11 s is the year 5138, 10**11 ms
# is March 1973). See docs/formats.md, "Timestamps".
SECONDS_CUTOFF = 100_000_000_000

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
DISPLAY_FORMAT = "%Y-%m-%dT%H:%M:%S"

_UNITS = {"ms": 1, "s": MS_PER_SECOND, "m": MS_PER_MINUTE, "h": MS_PER_HOUR, "d": MS_PER_DAY, "w": MS_PER_WEEK}
_PART_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h|d|w)")
_FORMAT_UNITS = (
    ("w", MS_PER_WEEK),
    ("d", MS_PER_DAY),
    ("h", MS_PER_HOUR),
    ("m", MS_PER_MINUTE),
    ("s", MS_PER_SECOND),
    ("ms", 1),
)
_ISO_RE = re.compile(
    r"(\d{4})-(\d{2})-(\d{2})"
    r"(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?)?"
    r"\s*(Z|[+-]\d{2}:?\d{2})?"
)
_RELATIVE_RE = re.compile(r"now\s*(?:([+-])\s*(\S+))?")


def parse_duration(text: str) -> int:
    """Parse ``"90s"``, ``"5m"``, ``"1h30m"``, ``"250ms"`` or a bare number of seconds into milliseconds."""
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
        return int(round(value * MS_PER_SECOND))
    pos = 0
    total = 0.0
    for match in _PART_RE.finditer(text):
        if match.start() != pos:
            raise ParseError(f"bad duration: {text!r}")
        total += float(match.group(1)) * _UNITS[match.group(2)]
        pos = match.end()
    if pos == 0 or pos != len(text):
        raise ParseError(f"bad duration: {text!r}")
    return int(round(total))


def format_duration(ms: int) -> str:
    """Short text for a duration: ``5_400_000`` -> ``"1h30m"``, ``250`` -> ``"250ms"``, ``0`` -> ``"0s"``.

    This is the inverse of :func:`parse_duration` for every whole number of milliseconds.
    """
    if ms < 0:
        raise ValueError("negative duration")
    rest = int(round(ms))
    parts = []
    for unit, size in _FORMAT_UNITS:
        if rest >= size:
            count, rest = divmod(rest, size)
            parts.append(f"{count}{unit}")
    return "".join(parts) or "0s"


def _number_to_ms(value: float) -> int:
    if abs(value) < SECONDS_CUTOFF:
        return int(round(value * MS_PER_SECOND))
    return int(round(value))


def _offset(text: Optional[str]) -> Optional[timezone]:
    if text is None:
        return None
    if text == "Z":
        return timezone.utc
    digits = text[1:].replace(":", "")
    hours, minutes = int(digits[:2]), int(digits[2:])
    if hours > 23 or minutes > 59:
        raise ParseError(f"bad UTC offset: {text!r}")
    delta = timedelta(hours=hours, minutes=minutes)
    return timezone(delta if text[0] == "+" else -delta)


def ensure_utc(dt: datetime) -> datetime:
    """``dt`` as an aware datetime in UTC; a naive ``dt`` is already UTC (CONTRIBUTING.md, "Time")."""
    return dt.astimezone(timezone.utc)


def datetime_to_ms(dt: datetime) -> int:
    return (ensure_utc(dt) - EPOCH) // timedelta(milliseconds=1)


def ms_to_datetime(ms: int) -> datetime:
    """The aware UTC datetime of a timestamp."""
    return EPOCH + timedelta(milliseconds=ms)


def parse_timestamp(text: str) -> int:
    """Parse a timestamp into milliseconds since the epoch.

    Accepted: a number of seconds or milliseconds (``"1709294400"``, ``"1709294400250"``, see
    :data:`SECONDS_CUTOFF`) or an ISO 8601 date and time with an optional UTC offset
    (``"2024-03-01T12:00:00Z"``, ``"2024-03-01 12:00:00.250+01:00"``, ``"2024-03-01T12:00"``,
    ``"2024-03-01"``).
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
        return _number_to_ms(value)
    match = _ISO_RE.fullmatch(text)
    if match is None:
        raise ParseError(f"bad timestamp: {text!r}")
    year, month, day, hour, minute, second, fraction, offset = match.groups()
    tz = _offset(offset)
    try:
        fields = [int(part or 0) for part in (year, month, day, hour, minute, second)]
        micro = int((fraction or "0").ljust(6, "0"))
    except ValueError:
        raise ParseError(f"bad timestamp: {text!r}") from None
    return datetime_to_ms(datetime(*fields, micro, tzinfo=tz))


def parse_time_arg(text: str, now_ms: int) -> int:
    """Parse a command line time: ``now``, ``now-1h``, ``now+5m`` or anything :func:`parse_timestamp` takes."""
    match = _RELATIVE_RE.fullmatch(text.strip())
    if match is None:
        return parse_timestamp(text)
    sign, amount = match.groups()
    if sign is None:
        return now_ms
    delta = parse_duration(amount)
    return now_ms - delta if sign == "-" else now_ms + delta


def to_datetime(ms: int) -> datetime:
    """The aware UTC datetime of a timestamp (alias of :func:`ms_to_datetime`)."""
    return ms_to_datetime(ms)


def format_timestamp(ms: int) -> str:
    """ISO 8601 in UTC: ``2024-03-01T12:00:00Z``, with ``.250`` before the ``Z`` when ms are not zero."""
    text = ms_to_datetime(ms).strftime(DISPLAY_FORMAT)
    if ms % MS_PER_SECOND:
        text += f".{ms % MS_PER_SECOND:03d}"
    return text + "Z"
