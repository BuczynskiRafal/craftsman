"""Numeric transforms: round, scale, clamp.

Numbers may arrive as strings (CSV without a schema); they are converted with
:func:`ingestor.types.convert`. A value that is not a number raises
:class:`~ingestor.errors.TransformError` naming the field. A record without a value in the field
is passed on unchanged.
"""

from __future__ import annotations

import decimal
from typing import Any

from .. import record as rec
from .. import types
from ..errors import TransformError
from .base import Transform, optional, require


def _number(op: str, name: str, value: Any) -> Any:
    if isinstance(value, (int, float, decimal.Decimal)) and not isinstance(value, bool):
        return value
    try:
        return types.convert("decimal", value)
    except ValueError as exc:
        raise TransformError(f"{op}: field {name!r}: {exc}") from None


def _value(op: str, record: dict, name: str) -> Any:
    """Return the number in field ``name`` of ``record``, or ``None`` when there is nothing to convert.

    Blank CSV cells count as no value, like missing fields, instead of failing the conversion.
    """
    value = rec.get_path(record, name)
    if not value or isinstance(value, str) and not value.strip():
        return None
    return _number(op, name, value)


class RoundTransform(Transform):
    """Round a numeric field to ``digits`` decimal places, halves away from zero."""

    op = "round"
    params = ("field", "digits")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.digits = optional(spec, "digits", int, self.op, 0)

    def _round(self, value: Any) -> Any:
        quantum = decimal.Decimal(1).scaleb(-self.digits)
        rounded = decimal.Decimal(str(value)).quantize(quantum, rounding=decimal.ROUND_HALF_UP)
        if isinstance(value, decimal.Decimal):
            return rounded
        if self.digits == 0:
            return int(rounded)
        return float(rounded)

    def process(self, record: dict) -> dict:
        number = _value(self.op, record, self.field)
        if number is None:
            return record
        new = rec.copy_record(record)
        rec.set_path(new, self.field, self._round(number))
        return new


class ScaleTransform(Transform):
    """Multiply a numeric field by ``factor`` and add ``offset``."""

    op = "scale"
    params = ("field", "factor", "offset")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.factor = optional(spec, "factor", (int, float), self.op, 1)
        self.offset = optional(spec, "offset", (int, float), self.op, 0)

    def _scale(self, value: Any) -> Any:
        if isinstance(value, decimal.Decimal):
            return value * decimal.Decimal(str(self.factor)) + decimal.Decimal(str(self.offset))
        return value * self.factor + self.offset

    def process(self, record: dict) -> dict:
        number = _value(self.op, record, self.field)
        if number is None:
            return record
        new = rec.copy_record(record)
        rec.set_path(new, self.field, self._scale(number))
        return new


class ClampTransform(Transform):
    """Limit a numeric field to ``[min, max]``; either bound may be omitted."""

    op = "clamp"
    params = ("field", "min", "max")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.low = optional(spec, "min", (int, float), self.op)
        self.high = optional(spec, "max", (int, float), self.op)
        if self.low is None and self.high is None:
            raise TransformError("clamp: give at least one of 'min' and 'max'")
        if self.low is not None and self.high is not None and self.low > self.high:
            raise TransformError("clamp: 'min' is greater than 'max'")

    def process(self, record: dict) -> dict:
        number = _value(self.op, record, self.field)
        if number is None:
            return record
        if self.low is not None and number < self.low:
            number = type(number)(self.low)
        if self.high is not None and number > self.high:
            number = type(number)(self.high)
        new = rec.copy_record(record)
        rec.set_path(new, self.field, number)
        return new
