import unittest
from datetime import timedelta

from authsvc import tokens
from authsvc.clock import to_epoch, to_iso
from authsvc.errors import InvalidToken, NotFound, TokenExpired, TokenRevoked
from tests.helpers import add_user, make_service


class ApiTokensTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")
        self.store = self.svc.api_tokens

    def test_create_and_authenticate(self):
        token, record = self.store.create(self.user.id, "  ci  deploy ")
        self.assertTrue(token.startswith(f"ak_{record.id}."))
        self.assertEqual(record.name, "ci deploy")
        self.assertEqual(record.expires_at, self.svc.clock.now() + timedelta(days=90))
        self.svc.clock.advance(hours=1)
        found = self.store.authenticate(token)
        self.assertEqual(found.id, record.id)
        self.assertEqual(self.store.get(record.id).last_used_at, self.svc.clock.now())

    def test_custom_ttl(self):
        _, record = self.store.create(self.user.id, "short", ttl=timedelta(days=1))
        self.assertEqual(record.expires_at, self.svc.clock.now() + timedelta(days=1))

    def test_expired(self):
        token, _ = self.store.create(self.user.id, "x", ttl=timedelta(hours=1))
        self.svc.clock.advance(hours=1)
        with self.assertRaises(TokenExpired):
            self.store.authenticate(token)

    def test_revoked(self):
        token, record = self.store.create(self.user.id, "x")
        self.assertTrue(self.store.revoke(record.id))
        with self.assertRaises(TokenRevoked):
            self.store.authenticate(token)

    def test_unknown_and_wrong_kind(self):
        with self.assertRaises(InvalidToken):
            self.store.authenticate("ak_nope")
        with self.assertRaises(InvalidToken):
            self.store.authenticate("ses_nope")
        with self.assertRaises(InvalidToken):
            self.store.authenticate("ak_77.secret")
        with self.assertRaises(InvalidToken):
            self.store.authenticate("ak_x.secret")
        with self.assertRaises(NotFound):
            self.store.get(77)

    def test_wrong_secret_for_existing_id(self):
        token, record = self.store.create(self.user.id, "x")
        with self.assertRaises(InvalidToken):
            self.store.authenticate(tokens.format_api_token(record.id, tokens.new_secret()))

    def test_only_the_secret_hash_is_stored(self):
        token, record = self.store.create(self.user.id, "x")
        stored = self.svc.db.scalar("SELECT token_hash FROM api_tokens WHERE id = ?", (record.id,))
        self.assertEqual(stored, tokens.hash_token(tokens.split_api_token(token)[1]))
        self.assertNotIn(token.split(".", 1)[1], stored)

    def test_token_without_embedded_id_still_works(self):
        legacy = tokens.generate(tokens.API)
        now = self.svc.clock.now()
        self.svc.db.execute(
            "INSERT INTO api_tokens (user_id, name, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (self.user.id, "old", tokens.hash_token(legacy), to_iso(now), to_epoch(now + timedelta(days=5))),
        )
        self.assertEqual(self.store.authenticate(legacy).name, "old")

    def test_scopes(self):
        token, record = self.store.create(self.user.id, "reader", scopes=("self:read", "tokens:read"))
        self.assertEqual(self.store.authenticate(token).scopes, ("self:read", "tokens:read"))
        _, unrestricted = self.store.create(self.user.id, "all")
        self.assertIsNone(unrestricted.scopes)

    def test_list_tokens(self):
        other = add_user(self.svc, "bob")
        _, a = self.store.create(self.user.id, "a")
        _, b = self.store.create(other.id, "b")
        self.store.revoke(b.id)
        rows = self.store.list_tokens()
        self.assertEqual([r["id"] for r in rows], [a.id])
        self.assertNotIn("token_hash", rows[0])
        self.assertIsNone(rows[0]["scopes"])
        self.assertEqual(len(self.store.list_tokens(include_revoked=True)), 2)
        self.assertEqual(self.store.list_tokens(user_id=other.id), [])

    def test_revoke_all(self):
        self.store.create(self.user.id, "a")
        self.store.create(self.user.id, "b")
        self.assertEqual(self.store.revoke_all_for_user(self.user.id), 2)


if __name__ == "__main__":
    unittest.main()
