import unittest

from authsvc.errors import NotFound
from tests.helpers import PASSWORD, add_user, make_service


class FamiliesTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.alice = add_user(self.svc, "alice")
        self.families = self.svc.families

    def test_create_and_get(self):
        family_id = self.families.create(self.alice.id, "cli")
        family = self.families.get(family_id)
        self.assertEqual((family.user_id, family.client_id, family.revoked_at), (self.alice.id, "cli", None))
        self.assertFalse(self.families.is_revoked(family_id))

    def test_unknown_family_counts_as_revoked(self):
        self.assertTrue(self.families.is_revoked("nope"))
        with self.assertRaises(NotFound):
            self.families.get("nope")

    def test_revoke_ends_tokens_and_sessions(self):
        token, _ = self.svc.login("alice", PASSWORD)
        refresh = self.svc.issue_refresh_token(token, "cli")
        result = self.svc.refresh(refresh, "cli")
        family_id = result.session.family_id
        self.assertTrue(self.families.revoke(family_id, reason="test"))
        self.assertFalse(self.families.revoke(family_id, reason="test"))
        self.assertTrue(all(s.revoked_at for s in self.svc.sessions.list_for_family(family_id)))
        self.assertTrue(all(r.revoked_at for r in self.svc.refresh_tokens.family_members(family_id)))
        self.assertEqual(self.families.get(family_id).revoke_reason, "test")
        self.svc.authenticate_session(token)

    def test_for_user(self):
        a = self.families.create(self.alice.id, "cli")
        self.svc.clock.advance(seconds=1)
        b = self.families.create(self.alice.id, "mobile")
        self.assertEqual([f.id for f in self.families.for_user(self.alice.id)], [a, b])
        self.assertEqual(self.families.revoke_all_for_user(self.alice.id, reason="logout"), 2)


if __name__ == "__main__":
    unittest.main()
