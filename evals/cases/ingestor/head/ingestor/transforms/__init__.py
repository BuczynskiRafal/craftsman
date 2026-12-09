"""Transform registry.

Transforms are configured as a list of specs, each with an ``op`` naming the transform::

    [{"op": "strip", "fields": ["name", "email"]},
     {"op": "lower", "fields": ["email"]},
     {"op": "filter", "field": "status", "cmp": "ne", "value": "deleted"}]

:func:`build_transforms` turns the specs into transform objects and :func:`apply_transforms` chains
them, lazily, in order.
"""

from __future__ import annotations

from typing import Iterable, Iterator

from ..errors import TransformError
from .base import Transform
from .compute import ConcatTransform, DateFormatTransform, SplitTransform
from .fields import DropTransform, RenameTransform, SelectTransform
from .fill import CoalesceTransform, FillDefaultTransform
from .filter import FilterTransform
from .numeric import ClampTransform, RoundTransform, ScaleTransform
from .text import LowerTransform, ReplaceTransform, StripTransform, TruncateTransform, UpperTransform

REGISTRY: dict[str, type[Transform]] = {}


def register(cls: type[Transform]) -> type[Transform]:
    """Add a transform class to the registry under its ``op``."""
    if not cls.op:
        raise TransformError(f"{cls.__name__} has no 'op'")
    if cls.op in REGISTRY and REGISTRY[cls.op] is not cls:
        raise TransformError(f"transform {cls.op!r} is already registered")
    REGISTRY[cls.op] = cls
    return cls


for _cls in (
    StripTransform,
    LowerTransform,
    UpperTransform,
    ReplaceTransform,
    TruncateTransform,
    RoundTransform,
    ScaleTransform,
    ClampTransform,
    RenameTransform,
    DropTransform,
    SelectTransform,
    FillDefaultTransform,
    CoalesceTransform,
    ConcatTransform,
    SplitTransform,
    DateFormatTransform,
    FilterTransform,
):
    register(_cls)


def build_transform(spec: dict) -> Transform:
    """Build one transform from its spec."""
    if not isinstance(spec, dict) or not isinstance(spec.get("op"), str):
        raise TransformError(f"a transform spec needs an 'op': {spec!r}")
    cls = REGISTRY.get(spec["op"])
    if cls is None:
        raise TransformError(f"unknown transform {spec['op']!r} (known: {', '.join(sorted(REGISTRY))})")
    return cls(spec)


def build_transforms(specs: Iterable[dict]) -> list[Transform]:
    """Build every transform of ``specs`` in order."""
    return [build_transform(spec) for spec in specs]


def apply_transforms(records: Iterable[dict], transforms: Iterable[Transform]) -> Iterator[dict]:
    """Chain ``transforms`` in order over ``records``; return the resulting stream."""
    stream = iter(records)
    for transform in transforms:
        stream = transform.stream(stream)
    return stream


__all__ = ["REGISTRY", "Transform", "apply_transforms", "build_transform", "build_transforms", "register"]
