"""Transforms for missing values: fill_default, coalesce.

Both use :func:`ingestor.record.is_missing`, so only absent fields and ``None`` count as missing;
an empty string or a zero is a value and is kept.
"""

from __future__ import annotations

from .. import record as rec
from ..errors import TransformError
from .base import Transform, field_list, require


class FillDefaultTransform(Transform):
    """Give missing fields a default: ``{"op": "fill_default", "defaults": {"qty": 1}}``."""

    op = "fill_default"
    params = ("defaults",)

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.defaults = require(spec, "defaults", dict, self.op)
        if not self.defaults:
            raise TransformError("fill_default: 'defaults' must not be empty")

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for name, default in self.defaults.items():
                if rec.is_missing(rec.get_path(new, name)):
                    rec.set_path(new, name, default)
            out.append(new)
        return out


class CoalesceTransform(Transform):
    """Set ``target`` to the first of ``sources`` that is not missing (or leave it missing)."""

    op = "coalesce"
    params = ("target", "sources")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.target = require(spec, "target", str, self.op)
        self.sources = field_list(spec, self.op, "sources")

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for name in self.sources:
                value = rec.get_path(new, name)
                if not rec.is_missing(value):
                    rec.set_path(new, self.target, value)
                    break
            out.append(new)
        return out
