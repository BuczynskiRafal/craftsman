"""Configuration.

The configuration file is JSON. Every key is optional; see docs/config.md for the reference::

    {
      "data": "metrics.json",
      "tick": "15s",
      "rollups": ["5m", "1h"],
      "retention": {"raw": "7d", "rollups": "90d"},
      "ingest": {"max_age": "1h", "max_future": "5m"},
      "alerts": {"rules": "rules.json", "silences": "silences.json", "every": "1m", "output": "alerts.log"},
      "save_every": "1m"
    }

Durations are read with :func:`metricsd.timeutil.parse_duration`, so every duration field of
:class:`Config` is in milliseconds. Relative paths are resolved against the directory of the
configuration file.
"""

from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Tuple

from .errors import ConfigError, ParseError
from .retention import RetentionPolicy
from .timeutil import parse_duration

DEFAULTS: Dict[str, Any] = {
    "data": "metrics.json",
    "tick": "15s",
    "rollups": ["5m", "1h"],
    "retention": {},
    "ingest": {"max_age": None, "max_future": "5m"},
    "alerts": {"rules": None, "silences": None, "every": "1m", "output": None},
    "save_every": "1m",
}
_SECTIONS = ("ingest", "alerts")


@dataclass(frozen=True)
class Config:
    data_path: str = "metrics.json"
    tick_ms: int = 15_000
    rollup_widths_ms: Tuple[int, ...] = (300_000, 3_600_000)
    retention: RetentionPolicy = field(default_factory=RetentionPolicy)
    max_age_ms: Optional[int] = None
    max_future_ms: int = 300_000
    rules_path: Optional[str] = None
    silences_path: Optional[str] = None
    alert_every_ms: int = 60_000
    alert_output: Optional[str] = None
    save_every_ms: int = 60_000


def _duration(value: Any, what: str) -> int:
    try:
        ms = parse_duration(str(value))
    except ParseError as exc:
        raise ConfigError(f"{what}: {exc}") from None
    if ms <= 0:
        raise ConfigError(f"{what} must be positive")
    return ms


def _optional_duration(value: Any, what: str) -> Optional[int]:
    return None if value in (None, "") else _duration(value, what)


def _path(value: Any, base_dir: str) -> Optional[str]:
    if value in (None, ""):
        return None
    return os.path.normpath(os.path.join(base_dir, str(value)))


def merge_defaults(data: Mapping[str, Any]) -> Dict[str, Any]:
    """The defaults overlaid with ``data`` (one level deep for the sections)."""
    unknown = set(data) - set(DEFAULTS)
    if unknown:
        raise ConfigError(f"unknown configuration keys: {', '.join(sorted(unknown))}")
    merged = copy.deepcopy(DEFAULTS)
    for key, value in data.items():
        if key in _SECTIONS:
            if not isinstance(value, Mapping):
                raise ConfigError(f"{key!r} must be an object")
            extra = set(value) - set(DEFAULTS[key])
            if extra:
                raise ConfigError(f"unknown {key} keys: {', '.join(sorted(extra))}")
            merged[key].update(value)
        else:
            merged[key] = value
    return merged


def from_dict(data: Mapping[str, Any], base_dir: str = ".") -> Config:
    merged = merge_defaults(data)
    widths = merged["rollups"]
    if not isinstance(widths, list):
        raise ConfigError("'rollups' must be a list of durations")
    retention = merged["retention"]
    if not isinstance(retention, Mapping):
        raise ConfigError("'retention' must be an object")
    return Config(
        data_path=_path(merged["data"], base_dir) or "metrics.json",
        tick_ms=_duration(merged["tick"], "tick"),
        rollup_widths_ms=tuple(sorted(_duration(w, "rollups") for w in widths)),
        retention=RetentionPolicy.from_config(retention),
        max_age_ms=_optional_duration(merged["ingest"]["max_age"], "ingest.max_age"),
        max_future_ms=_duration(merged["ingest"]["max_future"], "ingest.max_future"),
        rules_path=_path(merged["alerts"]["rules"], base_dir),
        silences_path=_path(merged["alerts"]["silences"], base_dir),
        alert_every_ms=_duration(merged["alerts"]["every"], "alerts.every"),
        alert_output=_path(merged["alerts"]["output"], base_dir),
        save_every_ms=_duration(merged["save_every"], "save_every"),
    )


def load_config(path: Optional[str] = None) -> Config:
    """Load a configuration file; None gives the defaults (relative to the current directory)."""
    if path is None:
        return from_dict({})
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except OSError as exc:
        raise ConfigError(f"cannot read configuration {path}: {exc}") from None
    except ValueError as exc:
        raise ConfigError(f"configuration {path} is not valid JSON: {exc}") from None
    if not isinstance(data, Mapping):
        raise ConfigError("the configuration must be a JSON object")
    return from_dict(data, os.path.dirname(os.path.abspath(path)))
