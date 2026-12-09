"""Configuration: ``jobrunner.json`` next to the jobfile, then ``JOBRUNNER_*`` variables.

Every key is optional (see docs/configuration.md). Relative paths are relative to the directory
of the configuration file (or the working directory when there is none). Durations are seconds,
except ``checkpoint_interval`` (milliseconds between two state checkpoints during a run).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any, Mapping

from jobrunner.errors import ConfigError

CONFIG_NAME = "jobrunner.json"


@dataclass(frozen=True)
class Config:
    jobfile: Path = Path("jobs.json")
    state_path: Path = Path(".jobrunner/state.json")
    store_dir: Path = Path(".jobrunner/runs")
    lock_path: Path = Path(".jobrunner/run.lock")
    event_log: Path | None = None
    fail_fast: bool = False
    strict_hooks: bool = False
    keep_runs: int = 50
    lock_stale_after: float = 6 * 3600.0
    workers: int = 4
    checkpoint_interval: int = 2000

    def with_overrides(self, **changes: Any) -> "Config":
        """A copy with the given fields replaced; ``None`` values are ignored."""
        return replace(self, **{k: v for k, v in changes.items() if v is not None})


PATH_KEYS = {"jobfile", "state_path", "store_dir", "lock_path", "event_log"}
BOOL_KEYS = {"fail_fast", "strict_hooks"}
INT_KEYS = {"keep_runs", "workers", "checkpoint_interval"}
FLOAT_KEYS = {"lock_stale_after"}

ENV = {
    "JOBRUNNER_JOBFILE": "jobfile",
    "JOBRUNNER_STATE": "state_path",
    "JOBRUNNER_STORE": "store_dir",
    "JOBRUNNER_FAIL_FAST": "fail_fast",
    "JOBRUNNER_STRICT_HOOKS": "strict_hooks",
    "JOBRUNNER_KEEP_RUNS": "keep_runs",
    "JOBRUNNER_WORKERS": "workers",
}

#: Upper bound of ``workers``; more threads only add contention for the state lock.
MAX_WORKERS = 64


def resolve_workers(value: int) -> int:
    """The number of worker threads for a ``workers`` setting.

    0 means one worker per CPU. Anything above MAX_WORKERS is a configuration error.
    """
    if value < 0:
        raise ConfigError("workers: cannot be negative")
    if value == 0:
        return min(os.cpu_count() or 1, MAX_WORKERS)
    if value > MAX_WORKERS:
        raise ConfigError(f"workers: at most {MAX_WORKERS}")
    return value


def _bool(key: str, value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off", ""}:
        return False
    raise ConfigError(f"{key}: expected a boolean, got {value!r}")


def convert(key: str, value: Any, base_dir: Path) -> Any:
    """``value`` of ``key`` converted to the type of the field."""
    if key in PATH_KEYS:
        if value is None:
            return None
        path = Path(str(value)).expanduser()
        return path if path.is_absolute() else base_dir / path
    if key in BOOL_KEYS:
        return _bool(key, value)
    try:
        if key in INT_KEYS:
            number: Any = int(value)
        elif key in FLOAT_KEYS:
            number = float(value)
        else:
            raise ConfigError(f"unknown configuration key {key!r}")
    except (TypeError, ValueError):
        raise ConfigError(f"{key}: not a number: {value!r}") from None
    if number < 0:
        raise ConfigError(f"{key}: cannot be negative")
    return number


def load_config(path: Path | None = None, env: Mapping[str, str] | None = None, cwd: Path | None = None) -> Config:
    """The configuration from ``path`` (or ``<cwd>/jobrunner.json`` if it exists) and ``env``."""
    cwd = Path(cwd) if cwd is not None else Path.cwd()
    values: dict[str, Any] = {}
    if path is None and (cwd / CONFIG_NAME).is_file():
        path = cwd / CONFIG_NAME
    base_dir = cwd
    if path is not None:
        path = Path(path)
        base_dir = path.resolve().parent
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise ConfigError(f"configuration file not found: {path}") from None
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{path}: invalid JSON: {exc}") from None
        if not isinstance(data, dict):
            raise ConfigError(f"{path}: expected an object")
        known = {f.name for f in fields(Config)}
        for key, value in data.items():
            if key not in known:
                raise ConfigError(f"{path}: unknown key {key!r}")
            values[key] = convert(key, value, base_dir)
    for var, key in ENV.items():
        if env is not None and var in env:
            values[key] = convert(key, env[var], cwd)
    for key in PATH_KEYS - set(values):
        default = getattr(Config(), key)
        if default is not None:
            values[key] = base_dir / default
    if "workers" in values:
        values["workers"] = resolve_workers(values["workers"])
    return Config(**values)
