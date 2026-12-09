"""Evaluation of alert rules at one instant (milliseconds since the epoch)."""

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
    at: int
    since: Optional[int]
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

    def evaluate(
        self, rules: Sequence[AlertRule], now_ms: int, silences: Sequence[Silence] = ()
    ) -> List[AlertEvent]:
        """Evaluate every rule at ``now_ms``; returns the firing and resolved events, in rule order."""
        events = []
        results_per_rule = self.engine.run_many([rule.expr for rule in rules], end_ms=now_ms)
        for rule, results in zip(rules, results_per_rule):
            seen = []
            transitions = []
            for result in results:
                seen.append(result.key)
                breached = rule.breached(result.value)
                transition = self.tracker.observe(rule, result.key, breached, result.value, now_ms)
                if transition is not None:
                    transitions.append(transition)
            transitions.extend(self.tracker.resolve_missing(rule, seen, now_ms))
            for transition in transitions:
                if transition.new in (FIRING, RESOLVED):
                    events.append(self._event(rule, transition, silences))
        return events
