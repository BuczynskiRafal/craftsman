import os
import tempfile
import unittest

from docvault import db, schema


class SchemaTest(unittest.TestCase):
    def test_migrate_is_idempotent(self):
        conn = db.connect()
        self.assertEqual(schema.migrate(conn), schema.LATEST)
        self.assertEqual(schema.migrate(conn), schema.LATEST)
        versions = [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")]
        self.assertEqual(versions, [number for number, _ in schema.MIGRATIONS])
        conn.close()

    def test_migrate_file_database_in_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "vault.db")
            conn = db.connect(path)
            with db.transaction(conn):
                conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
                for statement in schema.MIGRATIONS[0][1]:
                    conn.execute(statement)
                conn.execute("INSERT INTO schema_version VALUES (1)")
            conn.close()
            conn = db.connect(path)
            self.assertEqual(schema.current_version(conn), 1)
            self.assertEqual(schema.migrate(conn), schema.LATEST)
            conn.close()


class TransactionTest(unittest.TestCase):
    def setUp(self):
        self.conn = db.connect()
        self.conn.execute("CREATE TABLE t (x INTEGER)")

    def tearDown(self):
        self.conn.close()

    def count(self):
        return db.fetch_value(self.conn, "SELECT COUNT(*) FROM t")

    def test_commit_and_rollback(self):
        with db.transaction(self.conn):
            self.conn.execute("INSERT INTO t VALUES (1)")
        with self.assertRaises(RuntimeError):
            with db.transaction(self.conn):
                self.conn.execute("INSERT INTO t VALUES (2)")
                raise RuntimeError("boom")
        self.assertEqual(self.count(), 1)

    def test_nested_rollback_keeps_outer_work(self):
        with db.transaction(self.conn):
            self.conn.execute("INSERT INTO t VALUES (1)")
            try:
                with db.transaction(self.conn):
                    self.conn.execute("INSERT INTO t VALUES (2)")
                    raise ValueError
            except ValueError:
                pass
        self.assertEqual(self.count(), 1)

    def test_helpers(self):
        self.assertEqual(db.placeholders(3), "?, ?, ?")
        with self.assertRaises(ValueError):
            db.placeholders(0)
        self.assertEqual(db.fetch_value(self.conn, "SELECT MAX(x) FROM t", default=-1), -1)
        row_id = db.insert(self.conn, "t", {"x": 7})
        self.assertEqual(db.fetch_one(self.conn, "SELECT x FROM t WHERE rowid = ?", (row_id,))["x"], 7)
        self.assertEqual(len(db.fetch_all(self.conn, "SELECT * FROM t")), 1)


if __name__ == "__main__":
    unittest.main()
