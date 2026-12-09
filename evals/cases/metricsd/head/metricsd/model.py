"""Core data types: samples and series keys.

A series is identified by its metric name and its label set. The key is a hashable tuple
``(name, canonical_labels)``; use :func:`series_key` to build one and :func:`key_labels` to get
the labels back as a dict. A point is a ``(timestamp, value)`` tuple whose timestamp is an ``int``
number of milliseconds since the epoch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from .labels import CanonicalLabels, canonical, format_labels

SeriesKey = Tuple[str, CanonicalLabels]
Point = Tuple[int, float]


def series_key(name: str, labels: Optional[Dict[str, str]] = None) -> SeriesKey:
    return (name, canonical(labels or {}))


def key_name(key: SeriesKey) -> str:
    return key[0]


def key_labels(key: SeriesKey) -> Dict[str, str]:
    return dict(key[1])


def format_key(key: SeriesKey) -> str:
    """``name{a="1"}``, as written in the text formats and shown by the CLI."""
    return key[0] + format_labels(key[1])


@dataclass
class Sample:
    """One measurement. ``ts`` (milliseconds) is None when the source did not say when it was
    taken; the ingestor then stamps it with the current time."""

    name: str
    value: float
    ts: Optional[int] = None
    labels: Dict[str, str] = field(default_factory=dict)

    def key(self) -> SeriesKey:
        return series_key(self.name, self.labels)
