"""Computed fields: concat, split, date_format."""

from __future__ import annotations

import datetime as _dt

from .. import record as rec
from .. import types
from ..errors import TransformError
from .base import Transform, field_list, optional, require


class ConcatTransform(Transform):
    """Join several fields into ``target`` with ``sep``; missing parts are skipped."""

    op = "concat"
    params = ("target", "fields", "sep")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.target = require(spec, "target", str, self.op)
        self.fields = field_list(spec, self.op)
        self.sep = optional(spec, "sep", str, self.op, " ")

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            parts = [rec.get_path(new, name) for name in self.fields]
            text = self.sep.join(str(p) for p in parts if not rec.is_missing(p))
            rec.set_path(new, self.target, text)
            out.append(new)
        return out


class SplitTransform(Transform):
    """Split a string field on ``sep`` into the fields named in ``into``.

    Extra parts are joined back into the last target; missing parts leave targets missing.
    """

    op = "split"
    params = ("field", "sep", "into")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.sep = require(spec, "sep", str, self.op)
        if not self.sep:
            raise TransformError("split: 'sep' must not be empty")
        self.into = field_list(spec, self.op, "into")

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            value = rec.get_path(new, self.field)
            if isinstance(value, str):
                parts = value.split(self.sep, len(self.into) - 1)
                for name, part in zip(self.into, parts):
                    rec.set_path(new, name, part)
            out.append(new)
        return out


class DateFormatTransform(Transform):
    """Reformat a date or date-time field with ``strftime`` ``format``."""

    op = "date_format"
    params = ("field", "format", "type")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.format = require(spec, "format", str, self.op)
        self.type = optional(spec, "type", str, self.op, "date")
        if self.type not in ("date", "datetime"):
            raise TransformError("date_format: 'type' must be 'date' or 'datetime'")

    def _format(self, value: object) -> str:
        if not isinstance(value, (_dt.date, _dt.datetime)):
            try:
                value = types.convert(self.type, value)
            except ValueError as exc:
                raise TransformError(f"date_format: field {self.field!r}: {exc}") from None
        return value.strftime(self.format)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            value = rec.get_path(new, self.field)
            if not rec.is_missing(value) and value != "":
                rec.set_path(new, self.field, self._format(value))
            out.append(new)
        return out
