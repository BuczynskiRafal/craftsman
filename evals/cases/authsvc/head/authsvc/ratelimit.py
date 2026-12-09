"""Fixed-window rate limiting stored in the database, shared by all worker processes."""

from __future__ import annotations

import math
from datetime import timedelta

from .clock import Clock, from_iso, to_iso
from .db import Database
from .errors import RateLimited


class RateLimiter:
    def __init__(self, db: Database, clock: Clock) -> None:
        self.db = db
        self.clock = clock

    def hit(self, key: str, limit: int, window: timedelta) -> int:
        """Count one attempt for ``key``; raise RateLimited when the window already has ``limit``.

        Returns the number of attempts in the current window, this one included.
        """
        now = self.clock.now()
        with self.db.transaction():
            row = self.db.query_one("SELECT window_start, hits FROM rate_limits WHERE key = ?", (key,))
            if row is None or from_iso(row["window_start"]) + window <= now:
                self.db.execute(
                    "INSERT OR REPLACE INTO rate_limits (key, window_start, hits) VALUES (?, ?, 1)",
                    (key, to_iso(now)),
                )
                return 1
            if row["hits"] >= limit:
                ends = from_iso(row["window_start"]) + window
                retry = max(1, math.ceil((ends - now).total_seconds()))
                raise RateLimited(f"too many attempts for {key}", retry_after=retry)
            self.db.execute("UPDATE rate_limits SET hits = hits + 1 WHERE key = ?", (key,))
            return int(row["hits"]) + 1

    def reset(self, key: str) -> None:
        self.db.execute("DELETE FROM rate_limits WHERE key = ?", (key,))

    def remaining(self, key: str, limit: int, window: timedelta) -> int:
        row = self.db.query_one("SELECT window_start, hits FROM rate_limits WHERE key = ?", (key,))
        if row is None or from_iso(row["window_start"]) + window <= self.clock.now():
            return limit
        return max(0, limit - int(row["hits"]))
