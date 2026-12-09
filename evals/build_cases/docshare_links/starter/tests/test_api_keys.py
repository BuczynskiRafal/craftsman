import unittest
from datetime import datetime, timedelta, timezone

from docshare import NotFound, PermissionDenied, Role, ValidationError

from tests.support import T0, world


class ApiKeyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def issue(self, user: str = "bob", **kwargs):
        return self.svc.create_api_key(f"user:{user}", self.w.ws, **kwargs)

    def test_secret_is_returned_once_and_stored_hashed(self) -> None:
        issued = self.issue(scope="editor")
        stored = self.svc.store.api_keys[issued.key_id]
        self.assertNotEqual(stored.secret_hash, issued.secret)
        self.assertNotIn(issued.secret, repr(stored))
        self.assertEqual(issued.principal, f"key:{issued.key_id}")

    def test_scope_cannot_exceed_issuer(self) -> None:
        with self.assertRaises(PermissionDenied):
            self.issue("carol", scope="editor")

    def test_keys_cannot_mint_keys(self) -> None:
        issued = self.issue(scope="editor")
        with self.assertRaises(PermissionDenied):
            self.svc.create_api_key(issued.principal, self.w.ws)

    def test_key_acts_with_its_scope(self) -> None:
        issued = self.issue(scope="viewer")
        principal = self.svc.authenticate_api_key(issued.secret)
        self.svc.get_document(principal, self.w.ws, self.w.doc)
        with self.assertRaises(PermissionDenied):
            self.svc.update_document(principal, self.w.ws, self.w.doc, "nope")

    def test_naive_expiry_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.issue(expires_at=datetime(2030, 3, 2, 12, 0))

    def test_past_expiry_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.issue(expires_at=T0)

    def test_expiry_normalized_to_utc(self) -> None:
        plus2 = timezone(timedelta(hours=2))
        issued = self.issue(expires_at=datetime(2030, 3, 1, 15, 0, tzinfo=plus2))
        self.assertEqual(issued.expires_at, T0 + timedelta(hours=1))
        self.assertEqual(issued.expires_at.utcoffset(), timedelta(0))

    def test_expiry_boundary_is_exclusive(self) -> None:
        issued = self.issue(expires_at=T0 + timedelta(hours=1))
        self.w.clock.set(T0 + timedelta(minutes=59, seconds=59))
        self.svc.authenticate_api_key(issued.secret)
        self.w.clock.set(T0 + timedelta(hours=1))
        with self.assertRaises(NotFound):
            self.svc.authenticate_api_key(issued.secret)

    def test_cached_resolution_does_not_outlive_key(self) -> None:
        issued = self.issue(expires_at=T0 + timedelta(hours=1))
        self.svc.get_document(issued.principal, self.w.ws, self.w.doc)
        self.w.clock.advance(hours=1)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document(issued.principal, self.w.ws, self.w.doc)

    def test_revocation_is_immediate_despite_cache(self) -> None:
        issued = self.issue()
        self.svc.get_document(issued.principal, self.w.ws, self.w.doc)
        self.svc.revoke_api_key("user:bob", self.w.ws, issued.key_id)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document(issued.principal, self.w.ws, self.w.doc)

    def test_only_owner_or_manager_revokes(self) -> None:
        issued = self.issue()
        with self.assertRaises(PermissionDenied):
            self.svc.revoke_api_key("user:carol", self.w.ws, issued.key_id)
        self.svc.revoke_api_key("user:alice", self.w.ws, issued.key_id)

    def test_key_dies_with_its_owner(self) -> None:
        issued = self.issue(scope="editor")
        self.svc.update_document(issued.principal, self.w.ws, self.w.doc, "by robot")
        self.svc.remove_member("user:alice", self.w.ws, "bob")
        with self.assertRaises(PermissionDenied):
            self.svc.get_document(issued.principal, self.w.ws, self.w.doc)

    def test_key_narrows_with_owner_demotion(self) -> None:
        issued = self.issue(scope="editor")
        self.svc.change_role("user:alice", self.w.ws, "bob", "viewer")
        with self.assertRaises(PermissionDenied):
            self.svc.update_document(issued.principal, self.w.ws, self.w.doc, "x")
        self.assertEqual(self.svc.get_document(issued.principal, self.w.ws, self.w.doc).version, 1)

    def test_key_is_workspace_scoped(self) -> None:
        other = self.svc.create_workspace("bob", "Side project").workspace_id
        theirs = self.svc.create_document("user:bob", other, "Side", "x").document_id
        issued = self.issue(scope="editor")
        with self.assertRaises(PermissionDenied):
            self.svc.get_document(issued.principal, other, theirs)

    def test_unknown_and_revoked_secrets_look_the_same(self) -> None:
        issued = self.issue()
        self.svc.revoke_api_key("user:bob", self.w.ws, issued.key_id)
        errors = []
        for secret in (issued.secret, "not-a-key", ""):
            with self.assertRaises(NotFound) as ctx:
                self.svc.authenticate_api_key(secret)
            errors.append(str(ctx.exception))
        self.assertEqual(len(set(errors)), 1)

    def test_list_keys_needs_manager(self) -> None:
        self.issue()
        with self.assertRaises(PermissionDenied):
            self.svc.list_api_keys("user:bob", self.w.ws)
        self.assertEqual(len(self.svc.list_api_keys("user:alice", self.w.ws)), 1)
        self.assertEqual(self.svc.list_api_keys("user:alice", self.w.ws)[0].scope, Role.VIEWER)


if __name__ == "__main__":
    unittest.main()
