"""Database schema as an ordered list of migrations.

A migration is a ``(version, description, steps)`` triple; a step is either an SQL statement or a
callable taking the :class:`~authsvc.db.Database`. Migrations are append-only: never edit one that
has shipped, add a new one instead. ``authsvc.migrations.migrate`` applies the pending ones.
"""

from __future__ import annotations

from typing import Callable, Union

from .db import Database

Step = Union[str, Callable[[Database], None]]

USERS = """
CREATE TABLE users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    disabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    password_changed_at TEXT NOT NULL
)
"""

USER_ROLES = """
CREATE TABLE user_roles (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    granted_at TEXT NOT NULL,
    granted_by INTEGER,
    PRIMARY KEY (user_id, role)
)
"""

SESSIONS = """
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    revoked_at TEXT
)
"""

API_TOKENS = """
CREATE TABLE api_tokens (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    expires_at TEXT NOT NULL,
    revoked_at TEXT
)
"""

REFRESH_TOKENS = """
CREATE TABLE refresh_tokens (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    expires_at TEXT NOT NULL,
    revoked_at TEXT
)
"""

RATE_LIMITS = """
CREATE TABLE rate_limits (
    key TEXT PRIMARY KEY,
    window_start TEXT NOT NULL,
    hits INTEGER NOT NULL
)
"""

AUDIT_LOG = """
CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY,
    at TEXT NOT NULL,
    event TEXT NOT NULL,
    actor_id INTEGER,
    subject_id INTEGER,
    ip TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '{}'
)
"""

MIGRATIONS: list[tuple[int, str, list[Step]]] = [
    (1, "users, roles and sessions", [USERS, USER_ROLES, SESSIONS,
                                      "CREATE INDEX sessions_user ON sessions(user_id)"]),
    (2, "api tokens", [API_TOKENS, "CREATE INDEX api_tokens_user ON api_tokens(user_id)"]),
    (3, "rate limits and audit log", [RATE_LIMITS, AUDIT_LOG,
                                      "CREATE INDEX audit_event ON audit_log(event, at)",
                                      "CREATE INDEX audit_subject ON audit_log(subject_id, at)"]),
    (4, "refresh tokens", [REFRESH_TOKENS,
                           "CREATE INDEX refresh_tokens_user ON refresh_tokens(user_id)"]),
]

LATEST = MIGRATIONS[-1][0]
