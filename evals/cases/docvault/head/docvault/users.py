"""User accounts."""

from __future__ import annotations

import sqlite3

from . import db, passwords
from .errors import Conflict, NotFound
from .models import User

COLUMNS = "id, email, name, password_hash, is_admin, disabled, created_at"


def create_user(
    conn: sqlite3.Connection,
    clock,
    email: str,
    name: str,
    password: str,
    *,
    is_admin: bool = False,
    iterations: int = passwords.DEFAULT_ITERATIONS,
) -> User:
    """Create a user; ``email`` must already be validated (lower case)."""
    if db.fetch_one(conn, "SELECT 1 FROM users WHERE email = ?", (email,)):
        raise Conflict(f"a user with email {email} exists", field="email")
    user_id = db.insert(
        conn,
        "users",
        {
            "email": email,
            "name": name,
            "password_hash": passwords.hash_password(password, iterations),
            "is_admin": 1 if is_admin else 0,
            "disabled": 0,
            "created_at": clock.iso(),
        },
    )
    return get_user(conn, user_id)


def get_user(conn: sqlite3.Connection, user_id: int) -> User:
    row = db.fetch_one(conn, f"SELECT {COLUMNS} FROM users WHERE id = ?", (user_id,))
    if row is None:
        raise NotFound(f"no user {user_id}")
    return User.from_row(row)


def find_by_email(conn: sqlite3.Connection, email: str) -> User:
    row = db.fetch_one(conn, f"SELECT {COLUMNS} FROM users WHERE email = ?", (email.lower(),))
    if row is None:
        raise NotFound(f"no user with email {email}")
    return User.from_row(row)


def list_users(conn: sqlite3.Connection, *, include_disabled: bool = False) -> list[User]:
    sql = f"SELECT {COLUMNS} FROM users"
    if not include_disabled:
        sql += " WHERE disabled = 0"
    return [User.from_row(r) for r in db.fetch_all(conn, sql + " ORDER BY id")]


def users_by_ids(conn: sqlite3.Connection, ids: list[int]) -> dict[int, User]:
    if not ids:
        return {}
    unique = sorted(set(ids))
    rows = db.fetch_all(conn, f"SELECT {COLUMNS} FROM users WHERE id IN ({db.placeholders(len(unique))})", unique)
    return {row["id"]: User.from_row(row) for row in rows}


def set_disabled(conn: sqlite3.Connection, user_id: int, disabled: bool) -> User:
    get_user(conn, user_id)
    conn.execute("UPDATE users SET disabled = ? WHERE id = ?", (1 if disabled else 0, user_id))
    if disabled:
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    return get_user(conn, user_id)
