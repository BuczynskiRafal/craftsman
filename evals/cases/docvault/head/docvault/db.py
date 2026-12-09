"""SQLite helpers.

Connections are opened in autocommit mode (``isolation_level=None``); a function that changes more
than one row, or reads a row and writes it back, wraps the work in :func:`transaction`. Every
query uses ``?`` placeholders for values. SQL text is only ever assembled from constants defined
in code (column lists, whitelisted sort columns, :func:`placeholders`), never from request data.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator, Sequence


def connect(path: str = ":memory:") -> sqlite3.Connection:
    """Open a connection with dict-like rows and foreign keys enforced."""
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Run a block atomically.

    The outermost call issues ``BEGIN IMMEDIATE`` (taking the write lock up front, so two writers
    cannot both read a row and then overwrite each other); nested calls use savepoints.
    """
    if conn.in_transaction:
        name = f"sp_{id(conn)}_{_depth(conn)}"
        conn.execute(f"SAVEPOINT {name}")
        try:
            yield conn
        except BaseException:
            conn.execute(f"ROLLBACK TO SAVEPOINT {name}")
            conn.execute(f"RELEASE SAVEPOINT {name}")
            raise
        else:
            conn.execute(f"RELEASE SAVEPOINT {name}")
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


_DEPTHS: dict[int, int] = {}


def _depth(conn: sqlite3.Connection) -> int:
    _DEPTHS[id(conn)] = _DEPTHS.get(id(conn), 0) + 1
    return _DEPTHS[id(conn)]


def fetch_one(conn: sqlite3.Connection, sql: str, params: Sequence = ()) -> sqlite3.Row | None:
    return conn.execute(sql, tuple(params)).fetchone()


def fetch_all(conn: sqlite3.Connection, sql: str, params: Sequence = ()) -> list[sqlite3.Row]:
    return conn.execute(sql, tuple(params)).fetchall()


def fetch_value(conn: sqlite3.Connection, sql: str, params: Sequence = (), default=None):
    row = conn.execute(sql, tuple(params)).fetchone()
    return default if row is None or row[0] is None else row[0]


def placeholders(count: int) -> str:
    """``?, ?, ?`` for an ``IN (...)`` list of ``count`` values."""
    if count < 1:
        raise ValueError("an IN list needs at least one value")
    return ", ".join("?" for _ in range(count))


def insert(conn: sqlite3.Connection, table: str, values: dict) -> int:
    """Insert one row; ``table`` and the keys of ``values`` come from code, never from input."""
    columns = ", ".join(values)
    sql = f"INSERT INTO {table} ({columns}) VALUES ({placeholders(len(values))})"
    return conn.execute(sql, tuple(values.values())).lastrowid
