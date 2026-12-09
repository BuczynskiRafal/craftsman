"""Value conversion for schema field types.

Readers hand over strings (CSV) or JSON values (JSON-lines). :func:`convert` turns either into the
Python value of a field type. CSV has no null, so for every type except ``str`` an empty string
converts to ``None`` (a missing value); for ``str`` the empty string is kept.
"""

from __future__ import annotations

import datetime as _dt
import decimal
from typing import Any, Callable

TRUE_WORDS = frozenset({"true", "t", "yes", "y", "1", "on"})
FALSE_WORDS = frozenset({"false", "f", "no", "n", "0", "off"})


def _to_str(raw: Any) -> str:
    if isinstance(raw, str):
        return raw
    if isinstance(raw, (dict, list)):
        raise ValueError("expected a scalar")
    return str(raw)


def _to_int(raw: Any) -> int:
    if isinstance(raw, bool):
        raise ValueError("expected an integer, got a boolean")
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float):
        if not raw.is_integer():
            raise ValueError(f"{raw!r} is not a whole number")
        return int(raw)
    text = str(raw).strip().replace("_", "")
    try:
        return int(text, 10)
    except ValueError:
        raise ValueError(f"{raw!r} is not an integer") from None


def _to_float(raw: Any) -> float:
    if isinstance(raw, bool):
        raise ValueError("expected a number, got a boolean")
    if isinstance(raw, (int, float)):
        return float(raw)
    try:
        return float(str(raw).strip())
    except ValueError:
        raise ValueError(f"{raw!r} is not a number") from None


def _to_decimal(raw: Any) -> decimal.Decimal:
    if isinstance(raw, bool):
        raise ValueError("expected a number, got a boolean")
    if isinstance(raw, float):
        raw = repr(raw)
    try:
        value = decimal.Decimal(str(raw).strip())
    except decimal.InvalidOperation:
        raise ValueError(f"{raw!r} is not a decimal number") from None
    if not value.is_finite():
        raise ValueError(f"{raw!r} is not a finite number")
    return value


def _to_bool(raw: Any) -> bool:
    if isinstance(raw, bool):
        return raw
    word = str(raw).strip().casefold()
    if word in TRUE_WORDS:
        return True
    if word in FALSE_WORDS:
        return False
    raise ValueError(f"{raw!r} is not a boolean")


def _to_date(raw: Any) -> _dt.date:
    if isinstance(raw, _dt.datetime):
        return raw.date()
    if isinstance(raw, _dt.date):
        return raw
    try:
        return _dt.date.fromisoformat(str(raw).strip())
    except ValueError:
        raise ValueError(f"{raw!r} is not a date (YYYY-MM-DD)") from None


def _to_datetime(raw: Any) -> _dt.datetime:
    if isinstance(raw, _dt.datetime):
        return raw
    text = str(raw).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return _dt.datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"{raw!r} is not an ISO 8601 date-time") from None


CONVERTERS: dict[str, Callable[[Any], Any]] = {
    "str": _to_str,
    "int": _to_int,
    "float": _to_float,
    "decimal": _to_decimal,
    "bool": _to_bool,
    "date": _to_date,
    "datetime": _to_datetime,
}


def known_types() -> list[str]:
    """Return the names of all field types."""
    return sorted(CONVERTERS)


def convert(type_name: str, raw: Any) -> Any:
    """Convert ``raw`` to the Python value of ``type_name``.

    Returns ``None`` for ``None`` and, except for ``str``, for the empty string. Raises
    ``ValueError`` with a short message when the value does not fit the type and ``KeyError`` for
    an unknown type name.
    """
    converter = CONVERTERS[type_name]
    if raw is None:
        return None
    if type_name != "str" and isinstance(raw, str) and raw.strip() == "":
        return None
    return converter(raw)


def to_json_value(value: Any) -> Any:
    """Return a JSON-serialisable form of a converted value (dates as ISO text, decimals as str)."""
    if isinstance(value, (_dt.date, _dt.datetime)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    return value
