import unittest

from authsvc import schema
from authsvc.clock import FixedClock
from authsvc.db import Database
from authsvc.migrations import current_version, migrate, pending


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
        for table in ("users", "user_roles", "sessions", "api_tokens", "refresh_tokens", "rate_limits", "audit_log"):
            self.assertIn(table, names)


if __name__ == "__main__":
    unittest.main()
