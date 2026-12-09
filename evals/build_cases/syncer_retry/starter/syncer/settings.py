"""Client settings.

Convention: every duration is an ``int`` number of milliseconds and its field name ends in
``_ms``; every size is an ``int`` number of bytes ending in ``_bytes``. Floats and bools are
rejected so a value of ``1.5`` can never be mistaken for seconds. Code that hands a duration to a
sleep or timeout API converts it with ``clock.ms_to_seconds``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Mapping

from .errors import ConfigError


@dataclass(frozen=True)
class Settings:
    request_timeout_ms: int = 30_000
    connect_timeout_ms: int = 5_000
    op_spacing_ms: int = 0
    pool_max_idle: int = 2
    max_file_bytes: int = 64 * 1024 * 1024
    oplog_path: str | None = None

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name.endswith("_ms") or f.name.endswith("_bytes") or f.name == "pool_max_idle":
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ConfigError(f"{f.name} must be an int, got {value!r}")
                if value < 0:
                    raise ConfigError(f"{f.name} must not be negative")
        if self.request_timeout_ms == 0 or self.connect_timeout_ms == 0:
            raise ConfigError("timeouts must be positive")
        if self.max_file_bytes == 0:
            raise ConfigError("max_file_bytes must be positive")
        if self.oplog_path is not None and not isinstance(self.oplog_path, str):
            raise ConfigError("oplog_path must be a string")

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "Settings":
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ConfigError(f"unknown setting(s): {', '.join(unknown)}")
        return cls(**dict(data))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def replace(self, **changes: Any) -> "Settings":
        data = self.to_dict()
        data.update(changes)
        return Settings.from_mapping(data)


def load_settings(path: str | Path) -> Settings:
    """Read settings from a JSON object file. Missing keys keep their defaults."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"settings file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"settings file is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("settings file must contain a JSON object")
    return Settings.from_mapping(raw)
