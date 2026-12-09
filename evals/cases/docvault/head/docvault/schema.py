"""Database schema and migrations.

Migrations are append-only: a released migration is never edited, a change is a new entry in
``MIGRATIONS``. ``migrate`` applies the missing ones in order, each in its own transaction, and
records the version in ``schema_version``.
"""

from __future__ import annotations

import sqlite3

from . import db

MIGRATIONS: list[tuple[int, list[str]]] = [
    (
        1,
        [
            """CREATE TABLE users (
                id INTEGER PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                disabled INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL
            )""",
            """CREATE TABLE documents (
                id INTEGER PRIMARY KEY,
                slug TEXT NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                owner_id INTEGER NOT NULL REFERENCES users(id),
                visibility TEXT NOT NULL DEFAULT 'private',
                version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                deleted_at TEXT
            )""",
            "CREATE INDEX documents_slug ON documents(slug)",
            """CREATE TABLE revisions (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                author_id INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL,
                UNIQUE (document_id, version)
            )""",
            """CREATE TABLE tags (
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                tag TEXT NOT NULL,
                PRIMARY KEY (document_id, tag)
            )""",
            """CREATE TABLE grants (
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id),
                level INTEGER NOT NULL,
                granted_by INTEGER NOT NULL REFERENCES users(id),
                created_at TEXT NOT NULL,
                PRIMARY KEY (document_id, user_id)
            )""",
        ],
    ),
    (
        2,
        [
            """CREATE TABLE attachments (
                id INTEGER PRIMARY KEY,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                uploader_id INTEGER NOT NULL REFERENCES users(id),
                filename TEXT NOT NULL,
                content_type TEXT NOT NULL,
                size INTEGER NOT NULL,
                blob_key TEXT NOT NULL,
                created_at TEXT NOT NULL,
                deleted_at TEXT
            )""",
            "CREATE INDEX attachments_document ON attachments(document_id)",
            """CREATE TABLE audit_log (
                id INTEGER PRIMARY KEY,
                actor_id INTEGER,
                action TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL
            )""",
            "CREATE INDEX audit_created ON audit_log(created_at)",
        ],
    ),
    (
        3,
        [
            """CREATE TABLE workspaces (
                id INTEGER PRIMARY KEY,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                settings TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE memberships (
                workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id),
                role TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (workspace_id, user_id)
            )""",
            "CREATE INDEX memberships_user ON memberships(user_id)",
            # Everything that exists before this migration belongs to the workspace "default".
            "INSERT INTO workspaces (id, slug, name, settings, created_at)"
            " VALUES (1, 'default', 'Default', '{}', strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))",
            "INSERT INTO memberships (workspace_id, user_id, role, created_at)"
            " SELECT 1, id, CASE WHEN is_admin = 1 THEN 'owner' ELSE 'editor' END, created_at FROM users",
            "ALTER TABLE documents ADD COLUMN workspace_id INTEGER NOT NULL DEFAULT 1",
            "ALTER TABLE tags ADD COLUMN workspace_id INTEGER NOT NULL DEFAULT 1",
            "ALTER TABLE grants ADD COLUMN workspace_id INTEGER NOT NULL DEFAULT 1",
            "ALTER TABLE attachments ADD COLUMN workspace_id INTEGER NOT NULL DEFAULT 1",
            "ALTER TABLE audit_log ADD COLUMN workspace_id INTEGER",
            "CREATE INDEX documents_workspace_slug ON documents(workspace_id, slug)",
            "CREATE INDEX tags_workspace_tag ON tags(workspace_id, tag)",
            "CREATE INDEX grants_workspace_user ON grants(workspace_id, user_id)",
            "CREATE INDEX attachments_workspace ON attachments(workspace_id)",
            "CREATE INDEX audit_workspace ON audit_log(workspace_id, id)",
        ],
    ),
]

LATEST = MIGRATIONS[-1][0]


def current_version(conn: sqlite3.Connection) -> int:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    return db.fetch_value(conn, "SELECT MAX(version) FROM schema_version", default=0)


def migrate(conn: sqlite3.Connection) -> int:
    """Apply every migration newer than the database; return the resulting version."""
    version = current_version(conn)
    for number, statements in MIGRATIONS:
        if number <= version:
            continue
        with db.transaction(conn):
            for statement in statements:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (number,))
        version = number
    return version
