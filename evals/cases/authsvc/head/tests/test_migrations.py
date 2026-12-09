import unittest
from datetime import datetime

from authsvc import schema
from authsvc.clock import UTC, FixedClock, to_epoch
from authsvc.db import Database
from authsvc.migrations import current_version, migrate, pending


def migrate_to(db, version, clock):
    """Apply the migrations up to ``version`` only, as an old release would have."""
    saved = list(schema.MIGRATIONS)
    try:
        schema.MIGRATIONS[:] = [m for m in saved if m[0] <= version]
        migrate(db, clock)
    finally:
        schema.MIGRATIONS[:] = saved


class MigrationsTest(unittest.TestCase):
    def test_fresh_database_gets_every_migration(self):
        db = Database(":memory:")
        self.assertEqual(current_version(db), 0)
        applied = migrate(db, FixedClock())
        self.assertEqual(applied, [v for v, _, _ in schema.MIGRATIONS])
        self.assertEqual(current_version(db), schema.LATEST)
        self.assertEqual(pending(db), [])

    def test_migrate_is_idempotent(self):
        db = Database(":memory:")
        migrate(db, FixedClock())
        self.assertEqual(migrate(db, FixedClock()), [])

    def test_versions_are_increasing(self):
        versions = [v for v, _, _ in schema.MIGRATIONS]
        self.assertEqual(versions, sorted(set(versions)))

    def test_tables_exist(self):
        db = Database(":memory:")
        migrate(db, FixedClock())
        names = {r["name"] for r in db.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table in ("users", "user_roles", "sessions", "api_tokens", "refresh_tokens", "rate_limits", "audit_log",
                      "token_families", "revoked_tokens"):
            self.assertIn(table, names)
        self.assertNotIn("sessions_v4", names)


class EpochExpiryMigrationTest(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock(datetime(2026, 3, 2, 9, 30, tzinfo=UTC))
        self.db = Database(":memory:")
        migrate_to(self.db, 4, self.clock)
        self.db.execute(
            "INSERT INTO users (id, username, email, password_hash, created_at, password_changed_at)"
            " VALUES (1, 'alice', 'a@example.com', 'x', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
        )
        self.db.execute(
            "INSERT INTO sessions (id, token_hash, user_id, created_at, last_seen_at, expires_at, ip)"
            " VALUES (7, 'h1', 1, '2026-03-01T08:00:00+00:00', '2026-03-01T08:00:00+00:00',"
            " '2026-03-08T08:00:00+00:00', '10.0.0.1')"
        )
        self.db.execute(
            "INSERT INTO api_tokens (id, user_id, name, token_hash, created_at, expires_at)"
            " VALUES (3, 1, 'ci', 'h2', '2026-01-01T00:00:00+00:00', '2026-04-01T00:00:00+00:00')"
        )
        self.db.execute(
            "INSERT INTO refresh_tokens (id, user_id, client_id, token_hash, created_at, expires_at, revoked_at)"
            " VALUES (5, 1, 'cli', 'h3', '2026-02-01T00:00:00+00:00', '2026-03-03T00:00:00+00:00',"
            " '2026-02-15T00:00:00+00:00')"
        )
        migrate(self.db, self.clock)

    def test_expiry_becomes_epoch_seconds(self):
        expected = {
            "sessions": to_epoch(datetime(2026, 3, 8, 8, tzinfo=UTC)),
            "api_tokens": to_epoch(datetime(2026, 4, 1, tzinfo=UTC)),
            "refresh_tokens": to_epoch(datetime(2026, 3, 3, tzinfo=UTC)),
        }
        for table, value in expected.items():
            row = self.db.query_one(f"SELECT expires_at, typeof(expires_at) AS t FROM {table}")
            self.assertEqual((row["expires_at"], row["t"]), (value, "integer"), table)

    def test_other_columns_are_kept(self):
        row = self.db.query_one("SELECT * FROM sessions WHERE id = 7")
        self.assertEqual((row["token_hash"], row["ip"], row["revoked_at"]), ("h1", "10.0.0.1", None))
        self.assertIsNone(row["scopes"])
        row = self.db.query_one("SELECT * FROM refresh_tokens WHERE id = 5")
        self.assertEqual(row["revoked_at"], "2026-02-15T00:00:00+00:00")
        self.assertIsNone(row["family_id"])

    def test_indexes_are_recreated(self):
        names = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type = 'index'")}
        self.assertLessEqual({"sessions_user", "sessions_expiry", "api_tokens_user", "refresh_tokens_family"}, names)


if __name__ == "__main__":
    unittest.main()
