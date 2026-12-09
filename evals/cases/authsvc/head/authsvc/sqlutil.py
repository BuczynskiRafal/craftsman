"""Helpers for building SQL safely.

Values are always bound as parameters. Identifiers and sort orders can not be bound, so they only
ever come from an allow-list in code: :func:`order_by` maps a user-facing sort key to a column and
accepts nothing else.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from .errors import ValidationError


def placeholders(count: int) -> str:
    if count < 1:
        raise ValueError("need at least one placeholder")
    return ", ".join("?" for _ in range(count))


def in_clause(column: str, values: Iterable[Any]) -> tuple[str, list[Any]]:
    """``column IN (?, ?, ...)`` and its parameters; an empty list matches nothing."""
    items = list(values)
    if not items:
        return "0", []
    return f"{column} IN ({placeholders(len(items))})", items


def escape_like(value: str, escape: str = "\\") -> str:
    """Escape ``%`` and ``_`` so ``value`` matches literally in ``LIKE ... ESCAPE '\\'``."""
    return value.replace(escape, escape * 2).replace("%", escape + "%").replace("_", escape + "_")


def like_prefix(value: str) -> str:
    return escape_like(value) + "%"


def order_by(spec: str, allowed: Mapping[str, str], default: str) -> str:
    """``ORDER BY`` clause for a sort spec such as ``"-created"`` or ``"username"``.

    ``allowed`` maps sort keys to SQL column expressions; a leading ``-`` sorts descending. Any key
    that is not in ``allowed`` raises :class:`ValidationError`.
    """
    key = (spec or default).strip()
    descending = key.startswith("-")
    key = key.lstrip("-")
    if key not in allowed:
        raise ValidationError(f"cannot sort by {key!r}; use one of {', '.join(sorted(allowed))}")
    return f"ORDER BY {allowed[key]} {'DESC' if descending else 'ASC'}"
