import unittest

from authsvc import sqlutil
from authsvc.errors import ValidationError


class SqlUtilTest(unittest.TestCase):
    def test_placeholders(self):
        self.assertEqual(sqlutil.placeholders(3), "?, ?, ?")
        with self.assertRaises(ValueError):
            sqlutil.placeholders(0)

    def test_in_clause(self):
        self.assertEqual(sqlutil.in_clause("id", [1, 2]), ("id IN (?, ?)", [1, 2]))
        self.assertEqual(sqlutil.in_clause("id", []), ("0", []))

    def test_escape_like(self):
        self.assertEqual(sqlutil.escape_like("50%_a\\b"), "50\\%\\_a\\\\b")
        self.assertEqual(sqlutil.like_prefix("10.0."), "10.0.%")

    def test_order_by(self):
        allowed = {"name": "u.username", "created": "u.created_at"}
        self.assertEqual(sqlutil.order_by("-created", allowed, "name"), "ORDER BY u.created_at DESC")
        self.assertEqual(sqlutil.order_by("", allowed, "name"), "ORDER BY u.username ASC")
        with self.assertRaises(ValidationError):
            sqlutil.order_by("password_hash", allowed, "name")
        with self.assertRaises(ValidationError):
            sqlutil.order_by("name; DROP TABLE users", allowed, "name")


if __name__ == "__main__":
    unittest.main()
