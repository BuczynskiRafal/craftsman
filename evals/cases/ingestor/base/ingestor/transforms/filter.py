"""Row filters: filter (keep records matching a condition)."""

from __future__ import annotations

import decimal
from typing import Any

from .. import record as rec
from ..errors import TransformError
from .base import Transform, optional, require

OPS = ("eq", "ne", "lt", "le", "gt", "ge", "in", "not_in", "missing", "present", "contains")


def _comparable(value: Any, target: Any) -> tuple[Any, Any]:
    """Make ``value`` comparable with ``target``: numbers compare as numbers, else as text."""
    if isinstance(target, (int, float)) and not isinstance(target, bool):
        try:
            return decimal.Decimal(str(value).strip()), decimal.Decimal(str(target))
        except decimal.InvalidOperation:
            return None, None
    return value, target


class FilterTransform(Transform):
    """Keep only the records whose ``field`` satisfies ``op`` against ``value``.

    ``missing``/``present`` take no value. Comparisons with a missing field are false, so
    ``{"op": "filter", "field": "qty", "cmp": "lt", "value": 5}`` drops records without ``qty``.
    ``negate: true`` inverts the condition.
    """

    op = "filter"
    params = ("field", "cmp", "value", "negate")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.cmp = require(spec, "cmp", str, self.op)
        if self.cmp not in OPS:
            raise TransformError(f"filter: unknown comparison {self.cmp!r} (known: {', '.join(OPS)})")
        self.value = spec.get("value")
        if self.cmp in ("in", "not_in") and not isinstance(self.value, list):
            raise TransformError(f"filter: {self.cmp!r} needs a list 'value'")
        if self.cmp not in ("missing", "present") and "value" not in spec:
            raise TransformError(f"filter: {self.cmp!r} needs a 'value'")
        self.negate = optional(spec, "negate", bool, self.op, False)

    def matches(self, record: dict) -> bool:
        value = rec.get_path(record, self.field)
        if self.cmp == "missing":
            result = rec.is_missing(value)
        elif self.cmp == "present":
            result = not rec.is_missing(value)
        elif rec.is_missing(value):
            result = False
        elif self.cmp == "in":
            result = value in self.value or str(value) in [str(v) for v in self.value]
        elif self.cmp == "not_in":
            result = value not in self.value and str(value) not in [str(v) for v in self.value]
        elif self.cmp == "contains":
            result = str(self.value) in str(value)
        else:
            left, right = _comparable(value, self.value)
            if left is None:
                result = False
            elif self.cmp == "eq":
                result = left == right
            elif self.cmp == "ne":
                result = left != right
            elif self.cmp == "lt":
                result = left < right
            elif self.cmp == "le":
                result = left <= right
            elif self.cmp == "gt":
                result = left > right
            else:
                result = left >= right
        return result != self.negate

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            if self.matches(record):
                out.append(record)
        return out
