"""Validation of metric names, labels and values before they reach the store."""

from __future__ import annotations

import math
import re
from typing import Mapping

from .errors import ValidationError
from .labels import LABEL_NAME_RE
from .model import Sample

METRIC_NAME_RE = re.compile(r"[a-zA-Z_:][a-zA-Z0-9_:]*")
RESERVED_LABEL_PREFIX = "__"
MAX_LABELS = 32
MAX_LABEL_VALUE_LENGTH = 1024


def validate_name(name: str) -> None:
    if not METRIC_NAME_RE.fullmatch(name):
        raise ValidationError(f"bad metric name: {name!r}")


def validate_labels(labels: Mapping[str, str]) -> None:
    if len(labels) > MAX_LABELS:
        raise ValidationError(f"too many labels ({len(labels)} > {MAX_LABELS})")
    for name, value in labels.items():
        if not LABEL_NAME_RE.fullmatch(name):
            raise ValidationError(f"bad label name: {name!r}")
        if name.startswith(RESERVED_LABEL_PREFIX):
            raise ValidationError(f"label names starting with '__' are reserved: {name!r}")
        if len(value) > MAX_LABEL_VALUE_LENGTH:
            raise ValidationError(f"label {name!r} is longer than {MAX_LABEL_VALUE_LENGTH} characters")


def validate_value(value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError(f"value must be a number, not {type(value).__name__}")
    if not math.isfinite(value):
        raise ValidationError(f"value must be finite, not {value!r}")


def validate_sample(sample: Sample) -> None:
    validate_name(sample.name)
    validate_labels(sample.labels)
    validate_value(sample.value)
