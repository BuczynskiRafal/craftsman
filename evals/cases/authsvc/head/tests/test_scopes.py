import unittest

from authsvc import scopes
from authsvc.errors import InsufficientScope, ValidationError
from authsvc.roles import ROLE_PERMISSIONS


class ScopesTest(unittest.TestCase):
    def test_parse_normalises(self):
        self.assertEqual(scopes.parse(" Sessions:Read self:read sessions:read "), ("self:read", "sessions:read"))
        self.assertEqual(scopes.parse(["tokens:*", "self:read"]), ("self:read", "tokens:*"))
        self.assertIsNone(scopes.parse(None))

    def test_parse_rejects(self):
        for bad in ("", "sessions", "sessions:", "sessions:fly", "nothing:*"):
            with self.assertRaises(ValidationError, msg=bad):
                scopes.parse(bad)

    def test_encode_decode(self):
        self.assertIsNone(scopes.encode(None))
        self.assertIsNone(scopes.decode(None))
        self.assertEqual(scopes.decode(scopes.encode(("a:b", "c:d"))), ("a:b", "c:d"))

    def test_allows(self):
        self.assertTrue(scopes.allows(None, "users:write"))
        self.assertTrue(scopes.allows(("sessions:read",), "sessions:read"))
        self.assertFalse(scopes.allows(("sessions:read",), "sessions:revoke"))
        self.assertTrue(scopes.allows(("sessions:*",), "sessions:revoke"))
        self.assertFalse(scopes.allows(("sessions:*",), "users:read"))

    def test_ensure_within(self):
        support = ROLE_PERMISSIONS["support"]
        scopes.ensure_within(None, support)
        scopes.ensure_within(("sessions:*",), support)
        with self.assertRaises(InsufficientScope):
            scopes.ensure_within(("users:write",), support)
        with self.assertRaises(InsufficientScope):
            scopes.ensure_within(("tokens:*",), support)

    def test_narrower(self):
        self.assertEqual(scopes.narrower(None, None), None)
        self.assertEqual(scopes.narrower(None, ("self:read",)), ("self:read",))
        self.assertEqual(scopes.narrower(("self:read", "users:read"), ("self:*",)), ("self:read",))
        with self.assertRaises(InsufficientScope):
            scopes.narrower(("users:read",), ("self:read",))


if __name__ == "__main__":
    unittest.main()
