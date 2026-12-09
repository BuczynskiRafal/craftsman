"""Evaluation of alert rules at one instant."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from ..model import SeriesKey, key_labels
from ..query.engine import QueryEngine
from .rules import AlertRule
from .silences import Silence, is_silenced
from .state import FIRING, RESOLVED, AlertTracker, Transition


@dataclass(frozen=True)
class AlertEvent:
    """A notification-worthy change: an alert started firing or was resolved."""

    rule: str
    key: SeriesKey
    status: str
    value: Optional[float]
    at: float
    since: Optional[float]
    severity: str
    summary: str
    silenced: bool = False

    def labels(self) -> Dict[str, str]:
        labels = key_labels(self.key)
        labels["alertname"] = self.rule
        labels["severity"] = self.severity
        return labels


class Evaluator:
    def __init__(self, engine: QueryEngine, tracker: Optional[AlertTracker] = None) -> None:
        self.engine = engine
        self.tracker = tracker if tracker is not None else AlertTracker()

    def _event(self, rule: AlertRule, transition: Transition, silences: Sequence[Silence]) -> AlertEvent:
        event = AlertEvent(
            rule=rule.name,
            key=transition.key,
            status=transition.new,
            value=transition.value,
            at=transition.at,
            since=transition.active_since,
            severity=rule.severity,
            summary=rule.summary,
        )
        silenced = is_silenced(list(silences), event.labels(), transition.at)
        return AlertEvent(**{**event.__dict__, "silenced": silenced})

    def evaluate(self, rules: Sequence[AlertRule], now: float, silences: Sequence[Silence] = ()) -> List[AlertEvent]:
        """Evaluate every rule at ``now``; returns the firing and resolved events, in rule order."""
        events = []
        for rule in rules:
            seen = []
            transitions = []
            for result in self.engine.run(rule.expr, end=now):
                seen.append(result.key)
                transition = self.tracker.observe(rule, result.key, rule.breached(result.value), result.value, now)
                if transition is not None:
                    transitions.append(transition)
            transitions.extend(self.tracker.resolve_missing(rule, seen, now))
            for transition in transitions:
                if transition.new in (FIRING, RESOLVED):
                    events.append(self._event(rule, transition, silences))
        return events
