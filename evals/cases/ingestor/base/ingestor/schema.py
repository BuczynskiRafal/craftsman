"""Schema definitions.

A schema lists the fields a record may carry, their types and constraints::

    {
      "fields": [
        {"name": "id", "type": "int", "required": true, "unique": true},
        {"name": "email", "type": "str", "pattern": "^[^@]+@[^@]+$"},
        {"name": "plan", "type": "str", "choices": ["free", "pro"]},
        {"name": "seats", "type": "int", "min": 1, "max": 500}
      ],
      "allow_extra": true
    }

``unique`` fields must not repeat within one input: every record that shares a value of a unique
field is rejected, not just the second one, because there is no way to tell which one is right.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import types
from .errors import SchemaError

_FIELD_KEYS = {"name", "type", "required", "unique", "choices", "min", "max", "pattern", "description"}


@dataclass(frozen=True)
class Field:
    name: str
    type: str = "str"
    required: bool = False
    unique: bool = False
    choices: tuple | None = None
    min: Any = None
    max: Any = None
    pattern: str | None = None
    description: str = ""

    def compiled_pattern(self) -> re.Pattern | None:
        return re.compile(self.pattern) if self.pattern else None


@dataclass(frozen=True)
class Schema:
    fields: tuple[Field, ...]
    allow_extra: bool = True
    _by_name: dict = field(default_factory=dict, compare=False, repr=False)

    def __post_init__(self) -> None:
        self._by_name.update({f.name: f for f in self.fields})

    def field(self, name: str) -> Field | None:
        return self._by_name.get(name)

    def names(self) -> list[str]:
        return [f.name for f in self.fields]

    def unique_fields(self) -> list[Field]:
        return [f for f in self.fields if f.unique]

    def required_fields(self) -> list[Field]:
        return [f for f in self.fields if f.required]


def _bound(spec: dict, key: str, type_name: str) -> Any:
    if key not in spec or spec[key] is None:
        return None
    try:
        return types.convert(type_name, spec[key])
    except ValueError as exc:
        raise SchemaError(f"field {spec['name']!r}: {key}: {exc}") from None


def field_from_dict(spec: Any) -> Field:
    """Build a :class:`Field` from its JSON form; raise :class:`SchemaError` when invalid."""
    if not isinstance(spec, dict) or not isinstance(spec.get("name"), str) or not spec["name"]:
        raise SchemaError(f"a field needs a non-empty 'name': {spec!r}")
    unknown = set(spec) - _FIELD_KEYS
    if unknown:
        raise SchemaError(f"field {spec['name']!r}: unknown keys {sorted(unknown)}")
    type_name = spec.get("type", "str")
    if type_name not in types.CONVERTERS:
        raise SchemaError(f"field {spec['name']!r}: unknown type {type_name!r} (known: {types.known_types()})")
    choices = spec.get("choices")
    if choices is not None:
        if not isinstance(choices, list) or not choices:
            raise SchemaError(f"field {spec['name']!r}: choices must be a non-empty list")
        try:
            choices = tuple(types.convert(type_name, c) for c in choices)
        except ValueError as exc:
            raise SchemaError(f"field {spec['name']!r}: choices: {exc}") from None
    pattern = spec.get("pattern")
    if pattern is not None:
        try:
            re.compile(pattern)
        except re.error as exc:
            raise SchemaError(f"field {spec['name']!r}: bad pattern: {exc}") from None
    return Field(
        name=spec["name"],
        type=type_name,
        required=bool(spec.get("required", False)),
        unique=bool(spec.get("unique", False)),
        choices=choices,
        min=_bound(spec, "min", type_name),
        max=_bound(spec, "max", type_name),
        pattern=pattern,
        description=str(spec.get("description", "")),
    )


def schema_from_dict(data: Any) -> Schema:
    """Build a :class:`Schema` from its JSON form."""
    if not isinstance(data, dict) or not isinstance(data.get("fields"), list):
        raise SchemaError("a schema needs a 'fields' list")
    fields = tuple(field_from_dict(spec) for spec in data["fields"])
    names = [f.name for f in fields]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise SchemaError(f"duplicate field names: {duplicates}")
    return Schema(fields=fields, allow_extra=bool(data.get("allow_extra", True)))


def load_schema(path: str | Path) -> Schema:
    """Read a schema from a JSON file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise SchemaError(f"cannot read schema {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise SchemaError(f"schema {path} is not valid JSON: {exc}") from None
    return schema_from_dict(data)
