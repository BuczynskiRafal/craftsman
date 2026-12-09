"""Base class and parameter helpers for transforms.

A transform is built from a JSON spec such as ``{"op": "strip", "fields": ["name"]}``. Its
:meth:`Transform.apply` takes the records produced by the previous stage and returns the records
for the next one. Transforms never modify the records they are given: they copy a record with
:func:`ingestor.record.copy_record` before changing it.
"""

from __future__ import annotations

from typing import Any, ClassVar

from ..errors import TransformError


class Transform:
    """Base class of all transforms; subclasses set ``op`` and implement :meth:`apply`."""

    op: ClassVar[str] = ""
    params: ClassVar[tuple[str, ...]] = ()

    def __init__(self, spec: dict) -> None:
        unknown = set(spec) - {"op", *self.params}
        if unknown:
            raise TransformError(f"{self.op}: unknown parameters {sorted(unknown)}")
        self.spec = dict(spec)

    def apply(self, records: list[dict]) -> list[dict]:
        raise NotImplementedError

    def describe(self) -> str:
        args = ", ".join(f"{k}={v!r}" for k, v in self.spec.items() if k != "op")
        return f"{self.op}({args})"

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.describe()}>"


def require(spec: dict, key: str, kind: type | tuple[type, ...], op: str) -> Any:
    """Return ``spec[key]`` or raise :class:`TransformError` when absent or of the wrong type."""
    if key not in spec:
        raise TransformError(f"{op}: missing parameter {key!r}")
    value = spec[key]
    if not isinstance(value, kind) or isinstance(value, bool) and kind is not bool:
        raise TransformError(f"{op}: parameter {key!r} has the wrong type ({type(value).__name__})")
    return value


def optional(spec: dict, key: str, kind: type | tuple[type, ...], op: str, default: Any = None) -> Any:
    """Like :func:`require` but returns ``default`` when ``key`` is absent."""
    if key not in spec:
        return default
    return require(spec, key, kind, op)


def field_list(spec: dict, op: str, key: str = "fields") -> list[str]:
    """Return a non-empty list of field names from ``spec[key]``."""
    fields = require(spec, key, list, op)
    if not fields or not all(isinstance(f, str) and f for f in fields):
        raise TransformError(f"{op}: {key!r} must be a non-empty list of field names")
    return fields
