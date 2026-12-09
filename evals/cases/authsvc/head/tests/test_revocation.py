import unittest

from authsvc.errors import TokenRevoked, ValidationError
from tests.helpers import PASSWORD, add_user, make_service


class RevocationListTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.alice = add_user(self.svc, "alice")
        self.revocations = self.svc.revocations

    def test_session_revoked_by_value(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.assertTrue(self.revocations.revoke_value(f"  {token}\n", reason="leaked"))
        with self.assertRaises(TokenRevoked):
            self.svc.sessions.authenticate(token)

    def test_refresh_token_revoked_by_value(self):
        session_token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(session_token, "cli")
        self.revocations.revoke_value(refresh)
        with self.assertRaises(TokenRevoked):
            self.svc.refresh(refresh, "cli")

    def test_idempotent(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.assertTrue(self.revocations.revoke_value(token))
        self.assertFalse(self.revocations.revoke_value(token))
        self.assertEqual(len(self.revocations), 1)

    def test_rejects_non_tokens(self):
        with self.assertRaises(ValidationError):
            self.revocations.revoke_value("hunter2")

    def test_entries_do_not_contain_the_value(self):
        token, _ = self.svc.login("alice", PASSWORD)
        self.revocations.revoke_value(token, revoked_by=1, reason="ticket 4711")
        entry = self.revocations.entries()[0]
        self.assertEqual((entry["kind"], entry["revoked_by"], entry["reason"]), ("session", 1, "ticket 4711"))
        self.assertNotIn(token, str(entry))
        self.assertEqual(self.revocations.entries(kind="api_token"), [])


if __name__ == "__main__":
    unittest.main()
