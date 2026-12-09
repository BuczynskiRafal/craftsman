"""Shared fixtures: an in-memory service with a fixed clock and cheap password hashing."""

from __future__ import annotations

from datetime import datetime

from authsvc.clock import UTC, FixedClock
from authsvc.config import Settings
from authsvc.db import Database
from authsvc.migrations import migrate
from authsvc.service import AuthService

START = datetime(2026, 3, 2, 9, 30, tzinfo=UTC)
PASSWORD = "correct horse battery"
TEST_SETTINGS = Settings(hash_iterations=1000)


def make_service(settings: Settings | None = None, start: datetime = START) -> AuthService:
    clock = FixedClock(start)
    db = Database(":memory:")
    migrate(db, clock)
    return AuthService(db, settings or TEST_SETTINGS, clock)


def add_user(service: AuthService, name: str, role: str = "user", password: str = PASSWORD):
    return service.register(name, f"{name}@example.com", password, role=role)


def add_admin(service: AuthService, name: str = "root"):
    return add_user(service, name, role="admin")
