"""Apply the migrations of :mod:`authsvc.schema` to a database."""

from __future__ import annotations

from .clock import Clock, SystemClock, to_iso
from .db import Database
from .schema import MIGRATIONS


def current_version(db: Database) -> int:
    exists = db.scalar("SELECT count(*) FROM sqlite_master WHERE type = 'table' AND name = 'schema_version'")
    if not exists:
        return 0
    return int(db.scalar("SELECT coalesce(max(version), 0) FROM schema_version"))


def pending(db: Database) -> list[tuple[int, str]]:
    have = current_version(db)
    return [(version, description) for version, description, _ in MIGRATIONS if version > have]


def migrate(db: Database, clock: Clock | None = None) -> list[int]:
    """Apply every pending migration, each in its own transaction; return the versions applied."""
    clock = clock or SystemClock()
    db.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        " version INTEGER PRIMARY KEY, description TEXT NOT NULL, applied_at TEXT NOT NULL)"
    )
    applied = []
    have = current_version(db)
    for version, description, steps in MIGRATIONS:
        if version <= have:
            continue
        with db.transaction():
            for step in steps:
                if callable(step):
                    step(db)
                else:
                    db.execute(step)
            db.execute(
                "INSERT INTO schema_version (version, description, applied_at) VALUES (?, ?, ?)",
                (version, description, to_iso(clock.now())),
            )
        applied.append(version)
    return applied
