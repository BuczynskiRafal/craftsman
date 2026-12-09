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

    def test_existing_data_moves_to_the_default_workspace(self):
        conn = db.connect()
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
        for number, statements in schema.MIGRATIONS[:2]:
            for statement in statements:
                conn.execute(statement)
            conn.execute("INSERT INTO schema_version VALUES (?)", (number,))
        conn.execute(
            "INSERT INTO users (id, email, name, password_hash, is_admin, created_at) VALUES"
            " (1, 'root@example.com', 'Root', 'x', 1, '2025-01-01T00:00:00Z'),"
            " (2, 'ann@example.com', 'Ann', 'x', 0, '2025-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO documents (id, slug, title, owner_id, created_at, updated_at)"
            " VALUES (5, 'plan', 'Plan', 2, '2025-01-01T00:00:00Z', '2025-01-01T00:00:00Z')"
        )
        conn.execute("INSERT INTO tags (document_id, tag) VALUES (5, 'ops')")
        self.assertEqual(schema.migrate(conn), schema.LATEST)
        self.assertEqual(db.fetch_value(conn, "SELECT slug FROM workspaces WHERE id = 1"), "default")
        roles = dict(conn.execute("SELECT user_id, role FROM memberships WHERE workspace_id = 1").fetchall())
        self.assertEqual(roles, {1: "owner", 2: "editor"})
        self.assertEqual(db.fetch_value(conn, "SELECT workspace_id FROM documents WHERE id = 5"), 1)
        self.assertEqual(db.fetch_value(conn, "SELECT workspace_id FROM tags WHERE document_id = 5"), 1)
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
