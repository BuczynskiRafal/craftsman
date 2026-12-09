import unittest

from authsvc.errors import InvalidToken, TokenExpired, TokenRevoked
from tests.helpers import add_user, make_service


class RefreshTokensTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")
        self.store = self.svc.refresh_tokens

    def test_issue_and_use(self):
        token, record = self.store.issue(self.user.id, "CLI")
        self.assertTrue(token.startswith("rt_"))
        self.assertEqual(record.client_id, "cli")
        used = self.store.use(token, "cli")
        self.assertEqual(used.id, record.id)

    def test_other_client(self):
        token, _ = self.store.issue(self.user.id, "cli")
        with self.assertRaises(InvalidToken):
            self.store.use(token, "mobile")

    def test_expired(self):
        token, _ = self.store.issue(self.user.id, "cli")
        self.svc.clock.advance(days=30)
        with self.assertRaises(TokenExpired):
            self.store.use(token, "cli")

    def test_revoked(self):
        token, _ = self.store.issue(self.user.id, "cli")
        self.assertTrue(self.store.revoke(token))
        with self.assertRaises(TokenRevoked):
            self.store.use(token, "cli")

    def test_revoke_all(self):
        self.store.issue(self.user.id, "cli")
        self.store.issue(self.user.id, "mobile")
        self.assertEqual(self.store.revoke_all_for_user(self.user.id), 2)
        self.assertTrue(all(r.revoked_at for r in self.store.list_for_user(self.user.id)))


if __name__ == "__main__":
    unittest.main()
