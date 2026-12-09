"""Field transforms: rename, drop, select."""

from __future__ import annotations

from .. import record as rec
from ..errors import TransformError
from .base import Transform, field_list, require


class RenameTransform(Transform):
    """Rename fields: ``{"op": "rename", "mapping": {"old": "new"}}``.

    A field that is absent stays absent. Renaming onto an existing field overwrites it.
    """

    op = "rename"
    params = ("mapping",)

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.mapping = require(spec, "mapping", dict, self.op)
        if not self.mapping or not all(isinstance(k, str) and isinstance(v, str) and v for k, v in self.mapping.items()):
            raise TransformError("rename: 'mapping' must map field names to new names")

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for old, target in self.mapping.items():
                if rec.has_path(new, old):
                    value = rec.get_path(new, old)
                    rec.delete_path(new, old)
                    rec.set_path(new, target, value)
            out.append(new)
        return out


class DropTransform(Transform):
    """Remove fields."""

    op = "drop"
    params = ("fields",)

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.fields = field_list(spec, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            new = rec.copy_record(record)
            for name in self.fields:
                rec.delete_path(new, name)
            out.append(new)
        return out


class SelectTransform(Transform):
    """Keep only the listed fields, in the listed order."""

    op = "select"
    params = ("fields",)

    def __init__(self, spec: dict) -> None:
        super().__init__(spec)
        self.fields = field_list(spec, self.op)

    def apply(self, records: list[dict]) -> list[dict]:
        out = []
        for record in records:
            out.append(rec.project(record, self.fields))
        return out
