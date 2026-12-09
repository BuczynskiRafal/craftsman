import unittest
from datetime import timedelta

from docshare import NotFound, PermissionDenied, Permission, Role, ValidationError
from docshare.permissions import PermissionCache, Resolution, authorize, can, effective_role, resolve, split_principal

from tests.support import T0, world


class PermissionCacheTests(unittest.TestCase):
    def test_get_put_and_hits(self) -> None:
        cache = PermissionCache()
        key = ("user:a", "ws-1", None)
        self.assertIsNone(cache.get(key, T0))
        cache.put(key, Resolution(Role.EDITOR))
        self.assertEqual(cache.get(key, T0).role, Role.EDITOR)
        self.assertEqual((cache.hits, cache.misses), (1, 1))

    def test_valid_until_is_exclusive(self) -> None:
        cache = PermissionCache()
        key = ("key:k", "ws-1", None)
        cache.put(key, Resolution(Role.VIEWER, valid_until=T0 + timedelta(hours=1)))
        self.assertIsNotNone(cache.get(key, T0 + timedelta(minutes=59, seconds=59)))
        self.assertIsNone(cache.get(key, T0 + timedelta(hours=1)))
        self.assertEqual(len(cache), 0)

    def test_invalidate_filters_combine(self) -> None:
        cache = PermissionCache()
        cache.put(("user:a", "ws-1", None), Resolution(Role.VIEWER))
        cache.put(("user:a", "ws-1", "doc-1"), Resolution(Role.VIEWER))
        cache.put(("user:b", "ws-1", "doc-1"), Resolution(Role.VIEWER))
        cache.put(("user:b", "ws-2", None), Resolution(Role.VIEWER))
        self.assertEqual(cache.invalidate(workspace_id="ws-1", document_id="doc-1"), 2)
        self.assertEqual(cache.invalidate(principal="user:b"), 1)
        self.assertEqual(len(cache), 1)
        self.assertEqual(cache.invalidate(), 1)


class AuthorizeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.w = world()
        self.svc = self.w.svc

    def test_roles_map_to_permissions(self) -> None:
        ws, doc = self.w.ws, self.w.doc
        self.assertTrue(can(self.svc, "user:carol", Permission.READ, workspace_id=ws, document_id=doc))
        self.assertFalse(can(self.svc, "user:carol", Permission.COMMENT, workspace_id=ws, document_id=doc))
        self.assertTrue(can(self.svc, "user:dave", Permission.COMMENT, workspace_id=ws, document_id=doc))
        self.assertFalse(can(self.svc, "user:dave", Permission.SHARE, workspace_id=ws, document_id=doc))
        self.assertTrue(can(self.svc, "user:bob", Permission.SHARE, workspace_id=ws, document_id=doc))
        self.assertFalse(can(self.svc, "user:bob", Permission.DELETE, workspace_id=ws, document_id=doc))

    def test_authorize_returns_role(self) -> None:
        self.assertEqual(authorize(self.svc, "user:bob", Permission.EDIT, workspace_id=self.w.ws), Role.EDITOR)

    def test_denied_error_carries_context(self) -> None:
        with self.assertRaises(PermissionDenied) as ctx:
            authorize(self.svc, "user:carol", Permission.EDIT, workspace_id=self.w.ws, document_id=self.w.doc)
        self.assertEqual(ctx.exception.document_id, self.w.doc)
        self.assertEqual(ctx.exception.permission, "edit")

    def test_malformed_principal(self) -> None:
        for bad in ("carol", "robot:1", "user:", 7):
            with self.assertRaises(ValidationError):
                split_principal(bad)

    def test_role_change_takes_effect_immediately(self) -> None:
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)  # warm the cache
        self.svc.change_role("user:alice", self.w.ws, "carol", "editor")
        self.svc.update_document("user:carol", self.w.ws, self.w.doc, "carol was here")
        self.svc.change_role("user:alice", self.w.ws, "carol", "viewer")
        with self.assertRaises(PermissionDenied):
            self.svc.update_document("user:carol", self.w.ws, self.w.doc, "again")

    def test_removed_member_loses_access_immediately(self) -> None:
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        self.svc.remove_member("user:alice", self.w.ws, "carol")
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:carol", self.w.ws, self.w.doc)

    def test_restricted_document_needs_grant(self) -> None:
        secret = self.svc.create_document("user:bob", self.w.ws, "HR", "salaries", restricted=True).document_id
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:carol", self.w.ws, secret)
        self.assertEqual(self.svc.get_document("user:alice", self.w.ws, secret).title, "HR")  # owner
        self.assertEqual(self.svc.get_document("user:bob", self.w.ws, secret).title, "HR")  # creator grant

    def test_restricting_invalidates_cache(self) -> None:
        self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        self.svc.set_restricted("user:bob", self.w.ws, self.w.doc, True)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:carol", self.w.ws, self.w.doc)

    def test_cross_workspace_member_has_no_role(self) -> None:
        other = self.svc.create_workspace("zed", "Other").workspace_id
        self.assertIsNone(effective_role(self.svc, "user:bob", other))
        self.assertEqual(effective_role(self.svc, "user:zed", other), Role.OWNER)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:zed", self.w.ws, self.w.doc)

    def test_document_from_other_workspace_is_not_found(self) -> None:
        other = self.svc.create_workspace("bob", "Bob's").workspace_id
        theirs = self.svc.create_document("user:bob", other, "Private", "x").document_id
        with self.assertRaises(NotFound):
            self.svc.get_document("user:bob", self.w.ws, theirs)

    def test_archived_workspace_denies_everyone(self) -> None:
        self.svc.archive_workspace("user:alice", self.w.ws)
        self.assertIsNone(resolve(self.svc, "user:alice", self.w.ws).role)
        with self.assertRaises(PermissionDenied):
            self.svc.get_document("user:alice", self.w.ws, self.w.doc)

    def test_cache_is_used(self) -> None:
        before = self.svc.cache.hits
        for _ in range(3):
            self.svc.get_document("user:carol", self.w.ws, self.w.doc)
        self.assertGreaterEqual(self.svc.cache.hits - before, 2)


if __name__ == "__main__":
    unittest.main()
