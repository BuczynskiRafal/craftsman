"""Text transforms: strip, lower, upper, replace, truncate."""

from __future__ import annotations

from .. import record as rec
from .base import Transform, field_list, optional, require


class StripTransform(Transform):
    """Strip surrounding whitespace (or ``chars``) from string fields."""

    op = "strip"
    params = ("fields", "chars")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.fields = field_list(spec, self.op)
        self.chars = optional(spec, "chars", str, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for name in self.fields:
                value = rec.get_path(new, name)
                if isinstance(value, str):
                    rec.set_path(new, name, value.strip(self.chars))
            out.append(new)
        return out


class LowerTransform(Transform):
    """Lower-case string fields."""

    op = "lower"
    params = ("fields",)

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.fields = field_list(spec, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for name in self.fields:
                value = rec.get_path(new, name)
                if isinstance(value, str):
                    rec.set_path(new, name, value.lower())
            out.append(new)
        return out


class UpperTransform(Transform):
    """Upper-case string fields."""

    op = "upper"
    params = ("fields",)

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.fields = field_list(spec, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for name in self.fields:
                value = rec.get_path(new, name)
                if isinstance(value, str):
                    rec.set_path(new, name, value.upper())
            out.append(new)
        return out


class ReplaceTransform(Transform):
    """Replace every occurrence of ``old`` with ``new`` in one string field."""

    op = "replace"
    params = ("field", "old", "new")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.old = require(spec, "old", str, self.op)
        self.new = require(spec, "new", str, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            value = rec.get_path(new, self.field)
            if isinstance(value, str) and self.old:
                rec.set_path(new, self.field, value.replace(self.old, self.new))
            out.append(new)
        return out


class TruncateTransform(Transform):
    """Cut a string field to at most ``length`` characters."""

    op = "truncate"
    params = ("field", "length")

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.field = require(spec, "field", str, self.op)
        self.length = require(spec, "length", int, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            value = rec.get_path(new, self.field)
            if isinstance(value, str) and len(value) > self.length:
                rec.set_path(new, self.field, value[: self.length])
            out.append(new)
        return out
