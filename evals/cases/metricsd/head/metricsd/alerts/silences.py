"""Silences: mute the notifications of matching alerts until a point in time.

A silences file is a JSON list of objects::

    {"matchers": "{alertname=\"cpu_high\",host=\"a\"}", "until": "2024-03-01 18:00",
     "comment": "maintenance"}

``matchers`` select alerts by the labels of their series plus ``alertname`` (the rule name) and
``severity``. ``until`` is anything :func:`metricsd.timeutil.parse_timestamp` accepts.

Operators edit this file by hand while the daemon runs, so it is read again on every evaluation
and an entry that cannot be read is skipped with a warning: one typo must not disable the other
silences, let alone alerting.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, List, Mapping, Optional, Tuple

from ..errors import ParseError, StoreError
from ..labels import Matcher, matches_all, parse_matchers
from ..timeutil import parse_timestamp

Warn = Callable[[str], None]


@dataclass(frozen=True)
class Silence:
    matchers: Tuple[Matcher, ...]
    until: float
    comment: str = ""

    def active(self, now: float) -> bool:
        return now < self.until

    def matches(self, labels: Mapping[str, str], now: float) -> bool:
        return self.active(now) and matches_all(self.matchers, labels)

    @classmethod
    def from_dict(cls, data: Any) -> "Silence":
        if not isinstance(data, dict):
            raise ParseError("a silence must be an object")
        if "until" not in data:
            raise ParseError("a silence needs 'until'")
        until = parse_timestamp(str(data["until"]))
        matchers = tuple(parse_matchers(str(data.get("matchers", ""))))
        if not matchers:
            raise ParseError("a silence needs at least one matcher")
        return cls(matchers, until, str(data.get("comment", "")))


def load_silences(entries: Any, warn: Optional[Warn] = None) -> List[Silence]:
    if not isinstance(entries, list):
        raise ParseError("a silences file must hold a JSON list")
    silences = []
    for index, entry in enumerate(entries):
        try:
            silences.append(Silence.from_dict(entry))
        except ParseError as exc:
            if warn is not None:
                warn(f"silence #{index} skipped: {exc}")
    return silences


def read_silences(path: str, warn: Optional[Warn] = None) -> List[Silence]:
    """Read a silences file; a file that does not exist means no silences."""
    try:
        with open(path, encoding="utf-8") as handle:
            entries = json.load(handle)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise StoreError(f"cannot read silences file {path}: {exc}") from None
    return load_silences(entries, warn)


def is_silenced(silences: List[Silence], labels: Mapping[str, str], now: float) -> bool:
    return any(s.matches(labels, now) for s in silences)
