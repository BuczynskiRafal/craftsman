import os
import tempfile
import unittest

from authsvc.db import Database


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.db.execute("CREATE TABLE t (k TEXT PRIMARY KEY, v INTEGER)")

    def tearDown(self):
        self.db.close()

    def test_transaction_commits(self):
        with self.db.transaction():
            self.db.execute("INSERT INTO t VALUES ('a', 1)")
        self.assertEqual(self.db.scalar("SELECT v FROM t WHERE k = 'a'"), 1)

    def test_transaction_rolls_back(self):
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                self.db.execute("INSERT INTO t VALUES ('a', 1)")
                raise RuntimeError("boom")
        self.assertIsNone(self.db.scalar("SELECT v FROM t WHERE k = 'a'"))
        self.assertFalse(self.db.in_transaction)

    def test_nested_joins_outer(self):
        with self.assertRaises(RuntimeError):
            with self.db.transaction():
                with self.db.transaction():
                    self.db.execute("INSERT INTO t VALUES ('a', 1)")
                self.assertTrue(self.db.in_transaction)
                raise RuntimeError("outer fails")
        self.assertIsNone(self.db.scalar("SELECT v FROM t WHERE k = 'a'"))

    def test_second_connection_waits_for_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.sqlite3")
            a, b = Database(path), Database(path, timeout=0.01)
            try:
                a.execute("CREATE TABLE t (v INTEGER)")
                with a.transaction():
                    a.execute("INSERT INTO t VALUES (1)")
                    with self.assertRaises(Exception):
                        with b.transaction():
                            pass
            finally:
                a.close()
                b.close()


if __name__ == "__main__":
    unittest.main()
