import unittest

from authsvc import audit, hashing
from authsvc.errors import AccountDisabled, InvalidCredentials, RateLimited
from tests.helpers import PASSWORD, TEST_SETTINGS, add_user, make_service


class LoginTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")

    def test_login_ok(self):
        token, session = self.svc.login("Alice", PASSWORD, ip="10.0.0.1", user_agent="test")
        self.assertEqual(session.user_id, self.user.id)
        self.assertEqual(self.svc.sessions.authenticate(token).id, session.id)
        self.assertEqual(self.svc.audit.query(event=audit.LOGIN_OK)[0].detail, {"session_id": session.id})

    def test_wrong_password_and_unknown_user_look_the_same(self):
        with self.assertRaises(InvalidCredentials) as a:
            self.svc.login("alice", "wrong password!")
        with self.assertRaises(InvalidCredentials) as b:
            self.svc.login("nobody", "wrong password!")
        self.assertEqual(str(a.exception), str(b.exception))

    def test_disabled(self):
        self.svc.users.set_disabled(self.user.id, True)
        with self.assertRaises(AccountDisabled):
            self.svc.login("alice", PASSWORD)

    def test_rate_limited_per_user(self):
        for i in range(TEST_SETTINGS.login_attempts):
            with self.assertRaises(InvalidCredentials):
                self.svc.login("alice", "wrong password!", ip=f"10.0.0.{i}")
        with self.assertRaises(RateLimited):
            self.svc.login("alice", PASSWORD, ip="10.0.0.99")
        self.assertTrue(self.svc.audit.query(event=audit.LOGIN_RATE_LIMITED))

    def test_success_resets_user_counter(self):
        for _ in range(TEST_SETTINGS.login_attempts - 1):
            with self.assertRaises(InvalidCredentials):
                self.svc.login("alice", "wrong password!", ip="10.0.0.1")
        self.svc.login("alice", PASSWORD, ip="10.0.0.2")
        with self.assertRaises(InvalidCredentials):
            self.svc.login("alice", "wrong password!", ip="10.0.0.3")

    def test_rehash_on_login(self):
        old = hashing.hash_password(PASSWORD, 500, version=1)
        self.svc.users.set_password_hash(self.user.id, old, changed=False)
        self.svc.login("alice", PASSWORD)
        stored = self.svc.users.get(self.user.id).password_hash
        self.assertFalse(hashing.needs_rehash(stored, TEST_SETTINGS.hash_iterations))
        self.assertTrue(self.svc.audit.query(event=audit.PASSWORD_REHASHED))

    def test_session_limit_applied(self):
        svc = make_service(TEST_SETTINGS.with_overrides(max_sessions_per_user=2))
        add_user(svc, "bob")
        for _ in range(3):
            svc.login("bob", PASSWORD)
            svc.clock.advance(minutes=1)
        bob = svc.users.find_by_username("bob")
        self.assertEqual(len(svc.sessions.list_for_user(bob.id)), 2)


if __name__ == "__main__":
    unittest.main()
