"""Record validation against a :class:`~ingestor.schema.Schema`.

Validation converts every known field to its type and checks the constraints. A record that
passes is returned converted; a record that fails becomes a :class:`Reject` that names every
problem found. ``on_invalid`` decides what happens to rejects: ``"reject"`` (the default) hands
them to ``on_reject``, ``"fail"`` raises :class:`~ingestor.errors.ValidationError` on the first one.

:func:`validate_stream` validates lazily, one record at a time; :func:`validate_records` is the
list form of it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator

from . import record as rec
from . import types
from .errors import ConfigError, ValidationError
from .schema import Field, Schema

ON_INVALID = ("reject", "fail")


@dataclass
class Reject:
    """A record that failed validation; ``index`` is its 0-based position in the input."""

    index: int
    record: dict
    errors: list[str]

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "errors": list(self.errors),
            "record": {k: types.to_json_value(v) for k, v in self.record.items()},
        }


@dataclass
class ValidationResult:
    valid: list[dict] = field(default_factory=list)
    rejects: list[Reject] = field(default_factory=list)


def _check_value(spec: Field, value: Any) -> list[str]:
    errors = []
    if spec.choices is not None and value not in spec.choices:
        errors.append(f"{spec.name}: {value!r} is not one of {list(spec.choices)}")
    if spec.min is not None and value < spec.min:
        errors.append(f"{spec.name}: {value!r} is below the minimum {spec.min!r}")
    if spec.max is not None and value > spec.max:
        errors.append(f"{spec.name}: {value!r} is above the maximum {spec.max!r}")
    pattern = spec.compiled_pattern()
    if pattern is not None and not pattern.search(str(value)):
        errors.append(f"{spec.name}: {value!r} does not match {spec.pattern!r}")
    return errors


def check_record(record: dict, schema: Schema) -> tuple[dict, list[str]]:
    """Return ``(converted_record, errors)`` for one record; the input is not modified."""
    out = rec.copy_record(record)
    errors: list[str] = []
    for spec in schema.fields:
        raw = record.get(spec.name)
        try:
            value = types.convert(spec.type, raw)
        except ValueError as exc:
            errors.append(f"{spec.name}: {exc}")
            continue
        if rec.is_missing(value):
            if spec.required:
                errors.append(f"{spec.name}: required")
            if spec.name in out:
                out[spec.name] = None
            continue
        out[spec.name] = value
        errors.extend(_check_value(spec, value))
    if not schema.allow_extra:
        extra = [k for k in record if schema.field(k) is None]
        if extra:
            errors.append(f"unexpected fields: {', '.join(extra)}")
    return out, errors


def _unique_key(spec: Field, raw: Any) -> Any:
    try:
        value = types.convert(spec.type, raw)
    except ValueError:
        return None
    if isinstance(value, str):
        return rec.normalize_key(value)
    return value


def duplicate_unique_values(records: Iterable[dict], schema: Schema) -> dict[str, set]:
    """Return, per unique field, the set of values that occur more than once in ``records``."""
    result: dict[str, set] = {}
    for spec in schema.unique_fields():
        seen: set = set()
        dupes: set = set()
        for record in records:
            key = _unique_key(spec, record.get(spec.name))
            if key is None:
                continue
            if key in seen:
                dupes.add(key)
            seen.add(key)
        result[spec.name] = dupes
    return result


def validate_stream(
    records: Iterable[dict],
    schema: Schema,
    on_invalid: str = "reject",
    on_reject: Callable[[Reject], None] | None = None,
    start_index: int = 0,
) -> Iterator[dict]:
    """Yield the converted valid records of ``records`` in input order.

    Every invalid record is passed to ``on_reject`` (or raises with ``on_invalid="fail"``).
    ``start_index`` is the index of the first record, for streams that do not start at the
    beginning of the input.

    Unique fields can only be checked once every value is known, so with unique fields an
    iterator is read into memory before the first record is yielded.
    """
    if on_invalid not in ON_INVALID:
        raise ConfigError(f"on_invalid must be one of {ON_INVALID}, not {on_invalid!r}")
    if schema.unique_fields() and isinstance(records, Iterator):
        records = list(records)
    duplicates = duplicate_unique_values(records, schema) if schema.unique_fields() else {}
    for index, record in enumerate(records, start_index):
        converted, errors = check_record(record, schema)
        for name, dupes in duplicates.items():
            key = _unique_key(schema.field(name), record.get(name))
            if key is not None and key in dupes:
                errors.append(f"{name}: duplicate value {record.get(name)!r}")
        if errors:
            if on_invalid == "fail":
                raise ValidationError(f"record {index}: {'; '.join(errors)}")
            if on_reject is not None:
                on_reject(Reject(index, record, errors))
            continue
        yield converted


def validate_records(records: Iterable[dict], schema: Schema, on_invalid: str = "reject") -> ValidationResult:
    """Validate ``records``; return the converted valid records and the rejects in input order."""
    result = ValidationResult()
    result.valid = list(validate_stream(records, schema, on_invalid, result.rejects.append))
    return result
