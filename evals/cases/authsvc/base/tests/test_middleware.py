import unittest

from authsvc.errors import PermissionDenied
from authsvc.middleware import Authenticator, bearer_token
from tests.helpers import PASSWORD, add_user, make_service


class MiddlewareTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.alice = add_user(self.svc, "alice")
        self.auth = Authenticator(self.svc)

    def test_bearer_token(self):
        self.assertEqual(bearer_token({"Authorization": "Bearer abc"}), "abc")
        self.assertEqual(bearer_token({"authorization": "bearer   abc "}), "abc")
        self.assertIsNone(bearer_token({"Authorization": "Basic abc"}))
        self.assertIsNone(bearer_token({}))

    def test_api_token(self):
        token, record = self.svc.create_api_token(self.alice.id, "x")
        p = self.auth.authenticate({"Authorization": f"Bearer {token}"})
        self.assertEqual((p.user_id, p.via, p.credential_id), (self.alice.id, "api_token", record.id))

    def test_session_cookie(self):
        token, session = self.svc.login("alice", PASSWORD)
        p = self.auth.authenticate({}, {"session": token})
        self.assertEqual((p.via, p.credential_id), ("session", session.id))

    def test_invalid_is_anonymous(self):
        self.assertIsNone(self.auth.authenticate({"Authorization": "Bearer ak_nope"}))
        self.assertIsNone(self.auth.authenticate({"Authorization": "Bearer rt_nope"}))
        self.assertIsNone(self.auth.authenticate({}, {"session": "garbage"}))
        self.assertIsNone(self.auth.authenticate({}))

    def test_require(self):
        token, _ = self.svc.login("alice", PASSWORD)
        p = self.auth.authenticate({}, {"session": token})
        self.assertIs(Authenticator.require(p, "self:read"), p)
        with self.assertRaises(PermissionDenied):
            Authenticator.require(p, "users:read")
        with self.assertRaises(PermissionDenied):
            Authenticator.require(None, "self:read")


if __name__ == "__main__":
    unittest.main()
