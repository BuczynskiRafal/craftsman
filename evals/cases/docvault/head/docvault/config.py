"""Configuration."""

from __future__ import annotations

from dataclasses import dataclass, fields

from . import passwords

MB = 1024 * 1024


@dataclass(frozen=True)
class Config:
    storage_root: str
    export_root: str
    db_path: str = ":memory:"
    cache_ttl: float = 300.0
    session_ttl: float = 12 * 3600.0
    user_quota_bytes: int | None = 200 * MB
    max_upload_bytes: int = 20 * MB
    max_export_bytes: int | None = None
    audit_keep_days: int = 365
    trash_keep_days: int = 30
    password_iterations: int = passwords.DEFAULT_ITERATIONS

    @classmethod
    def from_mapping(cls, data: dict) -> "Config":
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(f"unknown configuration keys: {', '.join(unknown)}")
        return cls(**data)
