"""Settings of an :class:`authsvc.service.AuthService`.

All durations are :class:`datetime.timedelta` values. ``Settings.from_mapping`` reads the flat
string form used by the ``AUTHSVC_*`` environment variables and the ``--set`` CLI option.
"""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from datetime import timedelta
from typing import Mapping

from .clock import parse_duration
from .errors import ValidationError


@dataclass(frozen=True)
class Settings:
    session_ttl: timedelta = timedelta(days=7)
    session_touch_interval: timedelta = timedelta(minutes=5)
    max_sessions_per_user: int = 10
    api_token_ttl: timedelta = timedelta(days=90)
    refresh_ttl: timedelta = timedelta(days=30)
    login_attempts: int = 5
    login_window: timedelta = timedelta(minutes=15)
    password_min_length: int = 10
    hash_iterations: int = 210_000
    audit_retention: timedelta = timedelta(days=365)

    def with_overrides(self, **changes: object) -> "Settings":
        return replace(self, **changes)

    @classmethod
    def from_mapping(cls, values: Mapping[str, str], prefix: str = "AUTHSVC_") -> "Settings":
        """Settings from ``{"AUTHSVC_SESSION_TTL": "12h", ...}``; unknown keys are ignored."""
        changes: dict[str, object] = {}
        for field in fields(cls):
            key = prefix + field.name.upper()
            if key not in values:
                continue
            raw = values[key]
            if field.type in ("timedelta", timedelta):
                changes[field.name] = parse_duration(raw)
            else:
                try:
                    changes[field.name] = int(raw)
                except ValueError as exc:
                    raise ValidationError(f"{key} must be an integer, got {raw!r}") from exc
        return cls(**changes)  # type: ignore[arg-type]


DEFAULT = Settings()
