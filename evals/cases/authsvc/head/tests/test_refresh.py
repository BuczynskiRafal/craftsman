import unittest

from authsvc import audit
from authsvc.clock import to_epoch, to_iso
from authsvc import tokens
from authsvc.errors import InvalidToken, TokenExpired, TokenReuseDetected, TokenRevoked
from tests.helpers import add_user, make_service


class RefreshTokensTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")
        self.store = self.svc.refresh_tokens

    def test_issue_starts_a_family(self):
        token, record = self.store.issue(self.user.id, "CLI")
        self.assertTrue(token.startswith("rt_"))
        self.assertEqual(record.client_id, "cli")
        self.assertIsNotNone(record.family_id)
        self.assertIsNone(record.parent_id)
        self.assertEqual(self.svc.families.get(record.family_id).user_id, self.user.id)

    def test_rotate_gives_child_in_same_family(self):
        token, parent = self.store.issue(self.user.id, "cli")
        self.svc.clock.advance(minutes=5)
        new_token, child = self.store.rotate(token, "cli")
        self.assertNotEqual(new_token, token)
        self.assertEqual(child.family_id, parent.family_id)
        self.assertEqual(child.parent_id, parent.id)
        self.assertEqual(self.store.get(parent.id).rotated_at, self.svc.clock.now())
        self.assertEqual(child.expires_at, self.svc.clock.now() + self.svc.settings.refresh_ttl)

    def test_chain_of_rotations(self):
        token, first = self.store.issue(self.user.id, "cli")
        for _ in range(3):
            token, record = self.store.rotate(token, "cli")
        members = self.store.family_members(first.family_id)
        self.assertEqual(len(members), 4)
        self.assertEqual([m.rotated_at is None for m in members], [False, False, False, True])

    def test_reuse_revokes_family(self):
        token, parent = self.store.issue(self.user.id, "cli")
        newer, _ = self.store.rotate(token, "cli")
        with self.assertRaises(TokenReuseDetected):
            self.store.rotate(token, "cli")
        self.assertTrue(self.svc.families.is_revoked(parent.family_id))
        with self.assertRaises(TokenRevoked):
            self.store.rotate(newer, "cli")
        self.assertTrue(self.svc.audit.query(event=audit.REFRESH_REUSED))

    def test_other_client(self):
        token, _ = self.store.issue(self.user.id, "cli")
        with self.assertRaises(InvalidToken):
            self.store.rotate(token, "mobile")

    def test_expired(self):
        token, _ = self.store.issue(self.user.id, "cli")
        self.svc.clock.advance(days=30)
        with self.assertRaises(TokenExpired):
            self.store.rotate(token, "cli")

    def test_revoked(self):
        token, record = self.store.issue(self.user.id, "cli")
        self.assertTrue(self.store.revoke(token))
        with self.assertRaises(TokenRevoked):
            self.store.rotate(token, "cli")
        self.assertTrue(self.svc.families.is_revoked(record.family_id))

    def test_wrong_kind(self):
        with self.assertRaises(InvalidToken):
            self.store.rotate("ses_abc", "cli")
        with self.assertRaises(InvalidToken):
            self.store.rotate("rt_unknown", "cli")

    def test_revoke_all(self):
        self.store.issue(self.user.id, "cli")
        self.store.issue(self.user.id, "mobile")
        self.assertEqual(self.store.revoke_all_for_user(self.user.id), 2)
        self.assertTrue(all(r.revoked_at for r in self.store.list_for_user(self.user.id)))
        self.assertTrue(all(f.revoked_at for f in self.svc.families.for_user(self.user.id)))

    def test_scopes_are_stored(self):
        _, record = self.store.issue(self.user.id, "cli", scopes=("self:read",))
        self.assertEqual(record.scopes, ("self:read",))

    def test_token_from_before_families_is_adopted(self):
        legacy = tokens.generate(tokens.REFRESH)
        now = self.svc.clock.now()
        self.svc.db.execute(
            "INSERT INTO refresh_tokens (user_id, client_id, token_hash, created_at, expires_at)"
            " VALUES (?, 'cli', ?, ?, ?)",
            (self.user.id, tokens.hash_token(legacy), to_iso(now), to_epoch(now + self.svc.settings.refresh_ttl)),
        )
        new_token, child = self.store.rotate(legacy, "cli")
        self.assertIsNotNone(child.family_id)
        old = self.store.list_for_user(self.user.id)[0]
        self.assertEqual(old.family_id, child.family_id)
        self.assertIsNotNone(old.rotated_at)
        with self.assertRaises(TokenReuseDetected):
            self.store.rotate(legacy, "cli")


if __name__ == "__main__":
    unittest.main()
