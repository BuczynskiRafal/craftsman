"""Base class and parameter helpers for transforms.

A transform is built from a JSON spec such as ``{"op": "strip", "fields": ["name"]}``. It works
on one record at a time: :meth:`Transform.process` returns the transformed record, or ``None`` to
drop it. :meth:`Transform.stream` applies it lazily to a stream of records and
:meth:`Transform.apply` to a list. Transforms never modify the records they are given: they copy a
record with :func:`ingestor.record.copy_record` before changing it, or return it unchanged.
"""

from __future__ import annotations

from typing import Any, ClassVar, Iterable, Iterator

from ..errors import TransformError


class Transform:
    """Base class of all transforms; subclasses set ``op`` and implement :meth:`process`."""

    op: ClassVar[str] = ""
    params: ClassVar[tuple[str, ...]] = ()

    def __init__(self, spec: dict) -> None:
        unknown = set(spec) - {"op", *self.params}
        if unknown:
            raise TransformError(f"{self.op}: unknown parameters {sorted(unknown)}")
        self.spec = dict(spec)

    def process(self, record: dict) -> dict | None:
        """Return the transformed record, or ``None`` when the record is dropped."""
        raise NotImplementedError

    def stream(self, records: Iterable[dict]) -> Iterator[dict]:
        """Lazily transform a stream of records; dropped records are left out."""
        for record in records:
            out = self.process(record)
            if out is not None:
                yield out

    def apply(self, records: Iterable[dict]) -> list[dict]:
        """Transform ``records`` and return the result as a list."""
        return list(self.stream(records))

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
