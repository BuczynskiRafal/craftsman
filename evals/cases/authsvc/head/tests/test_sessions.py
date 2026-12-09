import unittest
from datetime import timedelta

from authsvc.errors import InvalidToken, NotFound, TokenExpired, TokenRevoked
from tests.helpers import TEST_SETTINGS, add_user, make_service


class SessionsTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")
        self.store = self.svc.sessions

    def test_create_and_authenticate(self):
        token, session = self.store.create(self.user.id, ip="10.0.0.1", user_agent="ua")
        self.assertTrue(token.startswith("ses_"))
        self.assertEqual(session.expires_at, self.svc.clock.now() + TEST_SETTINGS.session_ttl)
        self.assertEqual(self.store.authenticate(token).id, session.id)

    def test_token_is_not_stored(self):
        token, _ = self.store.create(self.user.id)
        self.assertIsNone(self.svc.db.query_one("SELECT 1 FROM sessions WHERE token_hash = ?", (token,)))

    def test_expiry_is_stored_as_epoch_seconds(self):
        _, session = self.store.create(self.user.id)
        row = self.svc.db.query_one("SELECT expires_at, typeof(expires_at) AS t FROM sessions WHERE id = ?",
                                    (session.id,))
        self.assertEqual(row["t"], "integer")
        self.assertEqual(row["expires_at"], int(session.expires_at.timestamp()))

    def test_wrong_kind_and_unknown(self):
        with self.assertRaises(InvalidToken):
            self.store.authenticate("ak_whatever")
        with self.assertRaises(InvalidToken):
            self.store.authenticate("ses_unknown")

    def test_expiry(self):
        token, _ = self.store.create(self.user.id)
        self.svc.clock.advance(days=7)
        with self.assertRaises(TokenExpired):
            self.store.authenticate(token)

    def test_revoke(self):
        token, session = self.store.create(self.user.id)
        self.assertTrue(self.store.revoke(session.id))
        self.assertFalse(self.store.revoke(session.id))
        with self.assertRaises(TokenRevoked):
            self.store.authenticate(token)

    def test_revoke_token(self):
        token, _ = self.store.create(self.user.id)
        self.assertTrue(self.store.revoke_token(token))
        with self.assertRaises(TokenRevoked):
            self.store.authenticate(token)

    def test_touch_is_throttled(self):
        token, session = self.store.create(self.user.id)
        self.svc.clock.advance(minutes=1)
        self.assertEqual(self.store.touch(session), session)

    def test_touch_records_last_seen(self):
        token, session = self.store.create(self.user.id)
        self.svc.clock.advance(minutes=10)
        touched = self.store.touch(session)
        self.assertEqual(touched.last_seen_at, self.svc.clock.now())

    def test_revoke_all_except_current(self):
        _, keep = self.store.create(self.user.id)
        self.store.create(self.user.id)
        self.store.create(self.user.id)
        self.assertEqual(self.store.revoke_all_for_user(self.user.id, except_session=keep.id), 2)
        self.assertEqual([s.id for s in self.store.list_for_user(self.user.id)], [keep.id])
        self.assertEqual(len(self.store.list_for_user(self.user.id, include_inactive=True)), 3)

    def test_enforce_limit_keeps_most_recent(self):
        store = self.store
        store.settings = TEST_SETTINGS.with_overrides(max_sessions_per_user=2)
        ids = []
        for _ in range(4):
            ids.append(store.create(self.user.id)[1].id)
            self.svc.clock.advance(minutes=1)
        self.assertEqual(store.enforce_limit(self.user.id), 2)
        self.assertEqual(sorted(s.id for s in store.list_for_user(self.user.id)), ids[2:])

    def test_create_with_explicit_expiry(self):
        expiry = self.svc.clock.now() + timedelta(hours=3)
        _, session = self.store.create(self.user.id, expires_at=expiry)
        self.assertEqual(session.expires_at, expiry)

    def test_scopes_and_family(self):
        family_id = self.svc.families.create(self.user.id, "cli")
        _, session = self.store.create(self.user.id, scopes=("self:read",), family_id=family_id)
        self.assertEqual((session.scopes, session.family_id), (("self:read",), family_id))
        self.assertEqual([s.id for s in self.store.list_for_family(family_id)], [session.id])
        _, plain = self.store.create(self.user.id)
        self.assertIsNone(plain.scopes)

    def test_revoked_by_value(self):
        token, _ = self.store.create(self.user.id)
        self.svc.revocations.revoke_value(token)
        with self.assertRaises(TokenRevoked):
            self.store.authenticate(token)

    def test_get_missing(self):
        with self.assertRaises(NotFound):
            self.store.get(12345)


if __name__ == "__main__":
    unittest.main()
