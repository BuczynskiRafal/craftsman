"""Alert state per (rule, series).

    inactive --breached--> pending --breached for `for`--> firing --not breached--> inactive
    inactive --breached, rule without `for`--> firing

A series that disappears from the rule's result (no data in the window) is treated as not breached.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from ..model import SeriesKey
from .rules import AlertRule

INACTIVE = "inactive"
PENDING = "pending"
FIRING = "firing"
RESOLVED = "resolved"


@dataclass
class AlertInstance:
    rule: str
    key: SeriesKey
    status: str = INACTIVE
    active_since: Optional[float] = None
    fired_at: Optional[float] = None
    value: Optional[float] = None


@dataclass(frozen=True)
class Transition:
    rule: str
    key: SeriesKey
    old: str
    new: str
    at: float
    value: Optional[float]
    active_since: Optional[float]


class AlertTracker:
    def __init__(self) -> None:
        self._instances: Dict[Tuple[str, SeriesKey], AlertInstance] = {}

    def get(self, rule: str, key: SeriesKey) -> Optional[AlertInstance]:
        return self._instances.get((rule, key))

    def observe(
        self, rule: AlertRule, key: SeriesKey, breached: bool, value: Optional[float], now: float
    ) -> Optional[Transition]:
        """Record one evaluation; returns the transition it caused, if any."""
        inst = self._instances.setdefault((rule.name, key), AlertInstance(rule.name, key))
        old = inst.status
        inst.value = value
        if breached:
            if inst.status == INACTIVE:
                inst.status = PENDING
                inst.active_since = now
            if inst.status == PENDING and now - inst.active_since >= rule.for_:
                inst.status = FIRING
                inst.fired_at = now
        elif inst.status != INACTIVE:
            since = inst.active_since
            inst.status = INACTIVE
            inst.active_since = None
            inst.fired_at = None
            return Transition(rule.name, key, old, RESOLVED if old == FIRING else INACTIVE, now, value, since)
        if inst.status != old:
            return Transition(rule.name, key, old, inst.status, now, value, inst.active_since)
        return None

    def resolve_missing(self, rule: AlertRule, seen: Iterable[SeriesKey], now: float) -> List[Transition]:
        """Mark every series of ``rule`` not in ``seen`` as not breached."""
        seen_set = set(seen)
        transitions = []
        for (name, key) in list(self._instances):
            if name == rule.name and key not in seen_set:
                transition = self.observe(rule, key, False, None, now)
                if transition is not None:
                    transitions.append(transition)
        return transitions

    def firing(self) -> List[AlertInstance]:
        return sorted(
            (i for i in self._instances.values() if i.status == FIRING), key=lambda i: (i.rule, i.key)
        )

    def pending(self) -> List[AlertInstance]:
        return sorted(
            (i for i in self._instances.values() if i.status == PENDING), key=lambda i: (i.rule, i.key)
        )
