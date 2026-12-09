import unittest

from docvault import audit, auth, passwords, users
from docvault.errors import Conflict, NotFound, Unauthorized

from .support import PASSWORD, RepoTestCase


class PasswordTest(unittest.TestCase):
    def test_hash_and_verify(self):
        stored = passwords.hash_password("s3cret", iterations=1000)
        self.assertTrue(passwords.verify_password("s3cret", stored))
        self.assertFalse(passwords.verify_password("wrong", stored))
        self.assertFalse(passwords.verify_password("s3cret", "garbage"))
        self.assertFalse(passwords.verify_password("s3cret", "md5$1$a$b"))


class UsersTest(RepoTestCase):
    def test_create_and_find(self):
        ann = self.user("ann@example.com")
        self.assertEqual(users.get_user(self.conn, ann.id), ann)
        self.assertEqual(users.find_by_email(self.conn, "ANN@example.com"), ann)
        with self.assertRaises(NotFound):
            users.get_user(self.conn, 999)
        with self.assertRaises(Conflict):
            self.user("ann@example.com")

    def test_list_and_disable(self):
        ann = self.user("ann@example.com")
        bob = self.user("bob@example.com")
        users.set_disabled(self.conn, bob.id, True)
        self.assertEqual([u.id for u in users.list_users(self.conn)], [ann.id])
        self.assertEqual(len(users.list_users(self.conn, include_disabled=True)), 2)
        self.assertEqual(set(users.users_by_ids(self.conn, [bob.id, ann.id, ann.id])), {ann.id, bob.id})
        self.assertEqual(users.users_by_ids(self.conn, []), {})


class AuthTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")

    def test_login_and_authenticate(self):
        token = auth.login(self.conn, self.clock, "ann@example.com", PASSWORD, ttl=60)
        self.assertEqual(auth.authenticate(self.conn, self.clock, token).id, self.ann.id)
        self.assertEqual(audit.list_entries(self.conn, action="login")[0].actor_id, self.ann.id)

    def test_wrong_password_and_unknown_email(self):
        with self.assertRaises(Unauthorized):
            auth.login(self.conn, self.clock, "ann@example.com", "nope")
        with self.assertRaises(Unauthorized):
            auth.login(self.conn, self.clock, "zed@example.com", PASSWORD)

    def test_token_expires(self):
        token = auth.login(self.conn, self.clock, "ann@example.com", PASSWORD, ttl=60)
        self.clock.advance(60)
        with self.assertRaises(Unauthorized):
            auth.authenticate(self.conn, self.clock, token)
        self.assertEqual(auth.purge_expired(self.conn, self.clock), 1)

    def test_disabled_user_loses_sessions(self):
        token = auth.login(self.conn, self.clock, "ann@example.com", PASSWORD)
        users.set_disabled(self.conn, self.ann.id, True)
        with self.assertRaises(Unauthorized):
            auth.authenticate(self.conn, self.clock, token)
        with self.assertRaises(Unauthorized):
            auth.login(self.conn, self.clock, "ann@example.com", PASSWORD)

    def test_logout(self):
        token = auth.login(self.conn, self.clock, "ann@example.com", PASSWORD)
        auth.logout(self.conn, token)
        with self.assertRaises(Unauthorized):
            auth.authenticate(self.conn, self.clock, token)
        with self.assertRaises(Unauthorized):
            auth.authenticate(self.conn, self.clock, "")


if __name__ == "__main__":
    unittest.main()
