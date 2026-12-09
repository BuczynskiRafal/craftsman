import unittest

from docvault import access, documents, permissions
from docvault.errors import Forbidden, NotFound
from docvault.permissions import NONE, OWNER, READ, WRITE

from .support import RepoTestCase


class AccessTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")
        self.bob = self.user("bob@example.com")
        self.doc = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "Plan")

    def level(self, user):
        return access.effective_level(self.conn, self.cache, user.id, self.doc)

    def test_owner_and_stranger(self):
        self.assertEqual(self.level(self.ann), OWNER)
        self.assertEqual(self.level(self.bob), NONE)
        with self.assertRaises(NotFound):
            access.require(self.conn, self.cache, self.bob.id, self.doc, READ)

    def test_grant_and_invalidate(self):
        self.assertEqual(self.level(self.bob), NONE)
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, READ, self.ann.id)
        self.assertEqual(self.level(self.bob), NONE, "cached until invalidated")
        access.invalidate_document(self.cache, self.doc.id)
        self.assertEqual(self.level(self.bob), READ)
        with self.assertRaises(Forbidden):
            access.require(self.conn, self.cache, self.bob.id, self.doc, WRITE)

    def test_shared_gives_read(self):
        shared = documents.update_document(
            self.conn, self.clock, self.ws_id, self.doc.id, self.ann.id, expected_version=1, visibility="shared"
        )
        self.assertTrue(access.can(self.conn, self.cache, self.bob.id, shared, READ))
        self.assertFalse(access.can(self.conn, self.cache, self.bob.id, shared, WRITE))

    def test_write_grant_on_shared_document(self):
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, WRITE, self.ann.id)
        shared = documents.update_document(
            self.conn, self.clock, self.ws_id, self.doc.id, self.ann.id, expected_version=1, visibility="shared"
        )
        self.assertEqual(access.effective_level(self.conn, self.cache, self.bob.id, shared), WRITE)

    def test_cache_expires(self):
        self.assertEqual(self.level(self.bob), NONE)
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, WRITE, self.ann.id)
        self.clock.advance(301)
        self.assertEqual(self.level(self.bob), WRITE)

    def test_invalidate_user_only_touches_that_user(self):
        self.level(self.ann)
        self.level(self.bob)
        self.assertEqual(access.invalidate_user(self.cache, self.bob.id), 1)
        self.assertIsNotNone(self.cache.get(access.permission_key(self.ann.id, self.doc.id)))

    def test_filter_readable(self):
        other = documents.create_document(self.conn, self.clock, self.ws_id, self.bob.id, "Bob's")
        visible = access.filter_readable(self.conn, self.cache, self.bob.id, [self.doc, other])
        self.assertEqual([d.id for d in visible], [other.id])


class PermissionsTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")
        self.bob = self.user("bob@example.com")
        self.doc = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "Plan")

    def test_grant_upserts(self):
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, READ, self.ann.id)
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, WRITE, self.ann.id)
        grants = permissions.list_grants(self.conn, self.ws_id, self.doc.id)
        self.assertEqual([(g.user_id, g.level) for g in grants], [(self.bob.id, WRITE)])
        self.assertEqual(permissions.documents_shared_with(self.conn, self.ws_id, self.bob.id), [self.doc.id])

    def test_only_read_and_write(self):
        with self.assertRaises(ValueError):
            permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, OWNER, self.ann.id)

    def test_revoke(self):
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, self.bob.id, READ, self.ann.id)
        self.assertTrue(permissions.revoke(self.conn, self.ws_id, self.doc.id, self.bob.id))
        self.assertFalse(permissions.revoke(self.conn, self.ws_id, self.doc.id, self.bob.id))
        self.assertEqual(permissions.granted_level(self.conn, self.bob.id, self.doc.id), NONE)
        with self.assertRaises(LookupError):
            permissions.get_grant(self.conn, self.doc.id, self.bob.id)

    def test_level_names(self):
        self.assertEqual(permissions.level_name(WRITE), "write")
        with self.assertRaises(ValueError):
            permissions.level_name(9)



class RoleLevelTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")
        self.doc = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "Plan")

    def test_admins_and_owners_manage_every_document(self):
        for role in ("admin", "owner"):
            member = self.user(f"{role}@example.com", role=role)
            self.assertEqual(access.effective_level(self.conn, self.cache, member.id, self.doc), OWNER)

    def test_viewer_grant_is_capped_at_read(self):
        viewer = self.user("vic@example.com", role="viewer")
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, viewer.id, WRITE, self.ann.id)
        self.assertEqual(access.effective_level(self.conn, self.cache, viewer.id, self.doc), READ)

    def test_grant_without_membership_gives_nothing(self):
        outsider = self.user("out@example.com", role=None)
        permissions.grant(self.conn, self.clock, self.ws_id, self.doc.id, outsider.id, WRITE, self.ann.id)
        self.assertEqual(permissions.granted_level(self.conn, outsider.id, self.doc.id), NONE)

    def test_role_level(self):
        self.assertEqual(permissions.role_level(None, WRITE), NONE)
        self.assertEqual(permissions.role_level("editor", WRITE), WRITE)
        self.assertEqual(permissions.role_level("editor", NONE), NONE)
        self.assertEqual(permissions.role_level("viewer", NONE), NONE)
        self.assertEqual(permissions.role_level("admin", NONE), OWNER)

    def test_unknown_document(self):
        self.assertEqual(permissions.granted_level(self.conn, self.ann.id, 999), NONE)

if __name__ == "__main__":
    unittest.main()
