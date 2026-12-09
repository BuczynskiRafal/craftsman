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

# --- version 5: expiry as epoch seconds, scopes, token families, revocation list -------------------

SESSIONS_V5 = """
CREATE TABLE sessions (
    id INTEGER PRIMARY KEY,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    ip TEXT NOT NULL DEFAULT '',
    user_agent TEXT NOT NULL DEFAULT '',
    revoked_at TEXT,
    scopes TEXT,
    family_id TEXT
)
"""

API_TOKENS_V5 = """
CREATE TABLE api_tokens (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT,
    scopes TEXT
)
"""

REFRESH_TOKENS_V5 = """
CREATE TABLE refresh_tokens (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL,
    last_used_at TEXT,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT,
    family_id TEXT,
    parent_id INTEGER,
    rotated_at TEXT,
    scopes TEXT
)
"""

TOKEN_FAMILIES = """
CREATE TABLE token_families (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    revoke_reason TEXT
)
"""

REVOKED_TOKENS = """
CREATE TABLE revoked_tokens (
    token_hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    revoked_at TEXT NOT NULL,
    revoked_by INTEGER,
    reason TEXT NOT NULL DEFAULT ''
)
"""

# Columns copied from the version 4 tables; expires_at is converted on the way.
_V4_COLUMNS = {
    "sessions": ("id", "token_hash", "user_id", "created_at", "last_seen_at", "expires_at", "ip", "user_agent",
                 "revoked_at"),
    "api_tokens": ("id", "user_id", "name", "token_hash", "created_at", "last_used_at", "expires_at",
                   "revoked_at"),
    "refresh_tokens": ("id", "user_id", "client_id", "token_hash", "created_at", "last_used_at", "expires_at",
                       "revoked_at"),
}


def _rebuild_with_epoch_expiry(db: Database, table: str, ddl: str) -> None:
    """Recreate ``table`` from ``ddl`` and copy its rows, turning ISO expiry text into epoch seconds."""
    columns = _V4_COLUMNS[table]
    selected = [
        "CAST(strftime('%s', expires_at) AS INTEGER)" if column == "expires_at" else column
        for column in columns
    ]
    db.execute(f"ALTER TABLE {table} RENAME TO {table}_v4")
    db.execute(ddl)
    db.execute(f"INSERT INTO {table} ({', '.join(columns)}) SELECT {', '.join(selected)} FROM {table}_v4")
    db.execute(f"DROP TABLE {table}_v4")


def _expiry_to_epoch(db: Database) -> None:
    _rebuild_with_epoch_expiry(db, "sessions", SESSIONS_V5)
    _rebuild_with_epoch_expiry(db, "api_tokens", API_TOKENS_V5)
    _rebuild_with_epoch_expiry(db, "refresh_tokens", REFRESH_TOKENS_V5)


MIGRATIONS: list[tuple[int, str, list[Step]]] = [
    (1, "users, roles and sessions", [USERS, USER_ROLES, SESSIONS,
                                      "CREATE INDEX sessions_user ON sessions(user_id)"]),
    (2, "api tokens", [API_TOKENS, "CREATE INDEX api_tokens_user ON api_tokens(user_id)"]),
    (3, "rate limits and audit log", [RATE_LIMITS, AUDIT_LOG,
                                      "CREATE INDEX audit_event ON audit_log(event, at)",
                                      "CREATE INDEX audit_subject ON audit_log(subject_id, at)"]),
    (4, "refresh tokens", [REFRESH_TOKENS,
                           "CREATE INDEX refresh_tokens_user ON refresh_tokens(user_id)"]),
    (5, "epoch expiry, scopes, token families, revocation list", [
        _expiry_to_epoch,
        "CREATE INDEX sessions_user ON sessions(user_id)",
        "CREATE INDEX sessions_expiry ON sessions(expires_at)",
        "CREATE INDEX sessions_family ON sessions(family_id)",
        "CREATE INDEX api_tokens_user ON api_tokens(user_id)",
        "CREATE INDEX refresh_tokens_user ON refresh_tokens(user_id)",
        "CREATE INDEX refresh_tokens_family ON refresh_tokens(family_id)",
        "CREATE INDEX refresh_tokens_expiry ON refresh_tokens(expires_at)",
        TOKEN_FAMILIES,
        "CREATE INDEX token_families_user ON token_families(user_id)",
        REVOKED_TOKENS,
    ]),
]

LATEST = MIGRATIONS[-1][0]
