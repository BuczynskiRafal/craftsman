"""Login sessions (bearer tokens)."""

from __future__ import annotations

import secrets
import sqlite3

from . import audit, db, passwords, users
from .errors import NotFound, Unauthorized
from .models import User

DEFAULT_TTL = 12 * 3600


def login(conn: sqlite3.Connection, clock, email: str, password: str, *, ttl: float = DEFAULT_TTL) -> str:
    """Check the password and return a new session token."""
    try:
        user = users.find_by_email(conn, email)
    except NotFound:
        raise Unauthorized("wrong email or password") from None
    if user.disabled or not passwords.verify_password(password, user.password_hash):
        raise Unauthorized("wrong email or password")
    token = secrets.token_hex(20)
    now = clock.now()
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user.id, now, now + ttl),
    )
    audit.record(conn, clock, user.id, "login", "user", user.id)
    return token


def authenticate(conn: sqlite3.Connection, clock, token: str) -> User:
    """The user of a valid, unexpired session token."""
    if not token:
        raise Unauthorized("missing token")
    row = db.fetch_one(conn, "SELECT user_id, expires_at FROM sessions WHERE token = ?", (token,))
    if row is None or row["expires_at"] <= clock.now():
        raise Unauthorized("invalid or expired token")
    user = users.get_user(conn, row["user_id"])
    if user.disabled:
        raise Unauthorized("account disabled")
    return user


def logout(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def purge_expired(conn: sqlite3.Connection, clock) -> int:
    return conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (clock.now(),)).rowcount
