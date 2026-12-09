"""Alert rules.

A rules file is a JSON list of objects::

    {"name": "cpu_high", "expr": "avg(cpu[5m])", "op": ">", "threshold": 0.9,
     "for": "10m", "severity": "page", "summary": "CPU above 90%"}

``expr`` is a query (see metricsd.query); the rule is breached for every series whose query value
compares true against the threshold. ``for`` (default ``0s``) is how long a series must stay
breached before the alert fires; until then it is pending. It is kept as ``for_ms``.
"""

from __future__ import annotations

import json
import operator
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Mapping

from ..errors import ConfigError, MetricsError
from ..query.functions import check_call
from ..query.parser import Call, parse_query
from ..timeutil import parse_duration

OPS: Dict[str, Callable[[float, float], bool]] = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
}
SEVERITIES = ("info", "warning", "page")
_KEYS = {"name", "expr", "op", "threshold", "for", "severity", "summary"}


@dataclass(frozen=True)
class AlertRule:
    name: str
    expr: str
    op: str
    threshold: float
    for_ms: int = 0
    severity: str = "warning"
    summary: str = ""

    def breached(self, value: float) -> bool:
        return OPS[self.op](value, self.threshold)


def parse_rule(data: Mapping[str, Any]) -> AlertRule:
    if not isinstance(data, Mapping):
        raise ConfigError("an alert rule must be an object")
    unknown = set(data) - _KEYS
    if unknown:
        raise ConfigError(f"unknown alert rule keys: {', '.join(sorted(unknown))}")
    try:
        name = str(data["name"])
        expr = str(data["expr"])
        op = str(data.get("op", ">"))
        threshold = float(data["threshold"])
    except KeyError as exc:
        raise ConfigError(f"alert rule is missing {exc.args[0]!r}") from None
    except (TypeError, ValueError):
        raise ConfigError(f"alert rule {data.get('name')!r}: threshold must be a number") from None
    if op not in OPS:
        raise ConfigError(f"alert rule {name!r}: unknown operator {op!r}")
    severity = str(data.get("severity", "warning"))
    if severity not in SEVERITIES:
        raise ConfigError(f"alert rule {name!r}: severity must be one of {', '.join(SEVERITIES)}")
    try:
        parsed = parse_query(expr)
        if isinstance(parsed, Call):
            check_call(parsed.fn, parsed.args)
        hold_ms = parse_duration(str(data.get("for", "0s")))
    except MetricsError as exc:
        raise ConfigError(f"alert rule {name!r}: {exc}") from None
    return AlertRule(name, expr, op, threshold, hold_ms, severity, str(data.get("summary", "")))


def parse_rules(items: Any) -> List[AlertRule]:
    if not isinstance(items, list):
        raise ConfigError("a rules file must hold a JSON list")
    rules = [parse_rule(item) for item in items]
    seen = set()
    for rule in rules:
        if rule.name in seen:
            raise ConfigError(f"duplicate alert rule name {rule.name!r}")
        seen.add(rule.name)
    return rules


def load_rules(path: str) -> List[AlertRule]:
    try:
        with open(path, encoding="utf-8") as handle:
            items = json.load(handle)
    except OSError as exc:
        raise ConfigError(f"cannot read rules file {path}: {exc}") from None
    except ValueError as exc:
        raise ConfigError(f"rules file {path} is not valid JSON: {exc}") from None
    return parse_rules(items)
