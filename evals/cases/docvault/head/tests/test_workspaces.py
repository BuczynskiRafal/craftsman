import unittest

from docvault import memberships, roles, workspaces
from docvault.errors import BadRequest, Conflict, NotFound

from .support import RepoTestCase


class RolesTest(unittest.TestCase):
    def test_order(self):
        self.assertTrue(roles.at_least("owner", "admin"))
        self.assertTrue(roles.at_least("editor", "editor"))
        self.assertFalse(roles.at_least("viewer", "editor"))
        with self.assertRaises(ValueError):
            roles.rank("guest")

    def test_clean_role(self):
        self.assertEqual(roles.clean_role("admin"), "admin")
        with self.assertRaises(BadRequest):
            roles.clean_role("Admin")


class WorkspacesTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")

    def test_default_workspace_exists(self):
        default = workspaces.get_workspace(self.conn, self.ws_id)
        self.assertEqual((default.slug, default.name), ("default", "Default"))
        self.assertEqual(workspaces.get_by_slug(self.conn, "DEFAULT").id, self.ws_id)

    def test_create_makes_the_creator_owner(self):
        acme = workspaces.create_workspace(self.conn, self.clock, "acme", "Acme", self.ann.id)
        self.assertEqual(memberships.get_role(self.conn, self.cache, acme.id, self.ann.id), "owner")
        mine = [(ws.slug, role) for ws, role in workspaces.workspaces_for_user(self.conn, self.ann.id)]
        self.assertEqual(mine, [("acme", "owner"), ("default", "editor")])
        with self.assertRaises(Conflict):
            workspaces.create_workspace(self.conn, self.clock, "acme", "Acme again", self.ann.id)

    def test_missing_workspace(self):
        with self.assertRaises(NotFound):
            workspaces.get_by_slug(self.conn, "nope")
        with self.assertRaises(NotFound):
            workspaces.get_workspace(self.conn, 99)

    def test_rename(self):
        self.assertEqual(workspaces.rename_workspace(self.conn, self.ws_id, "Main").name, "Main")

    def test_settings_defaults_and_updates(self):
        self.assertEqual(workspaces.cached_settings(self.conn, self.cache, self.ws_id), workspaces.DEFAULT_SETTINGS)
        workspaces.update_settings(self.conn, self.ws_id, {"allow_export": False})
        updated = workspaces.update_settings(self.conn, self.ws_id, {"storage_limit_mb": 50})
        self.assertEqual((updated["allow_export"], updated["storage_limit_mb"]), (False, 50))
        self.assertEqual(updated["search_order"], "desc")

    def test_cached_settings_until_invalidated(self):
        workspaces.cached_settings(self.conn, self.cache, self.ws_id)
        workspaces.update_settings(self.conn, self.ws_id, {"allow_export": False})
        self.assertTrue(workspaces.cached_settings(self.conn, self.cache, self.ws_id)["allow_export"])
        self.cache.invalidate(workspaces.settings_key(self.ws_id))
        self.assertFalse(workspaces.cached_settings(self.conn, self.cache, self.ws_id)["allow_export"])

    def test_cached_settings_are_not_shared(self):
        first = workspaces.cached_settings(self.conn, self.cache, self.ws_id)
        first["allow_export"] = False
        self.assertTrue(workspaces.cached_settings(self.conn, self.cache, self.ws_id)["allow_export"])

    def test_validate_settings(self):
        self.assertEqual(workspaces.validate_settings({"export_limit_mb": None}), {"export_limit_mb": None})
        self.assertEqual(workspaces.validate_settings({"search_sort": "title"}), {"search_sort": "title"})
        bad = [
            {},
            [],
            {"colour": "blue"},
            {"default_visibility": "public"},
            {"search_order": "sideways"},
            {"search_sort": "body"},
            {"storage_limit_mb": 0},
            {"storage_limit_mb": True},
            {"export_limit_mb": "10"},
            {"allow_export": "yes"},
        ]
        for changes in bad:
            with self.assertRaises(BadRequest, msg=changes):
                workspaces.validate_settings(changes)


class MembershipsTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com", role="owner")
        self.bob = self.user("bob@example.com", role=None)

    def test_add_and_get_role(self):
        self.assertEqual(memberships.get_role(self.conn, self.cache, self.ws_id, self.bob.id), memberships.NOT_A_MEMBER)
        memberships.add_member(self.conn, self.cache, self.clock, self.ws_id, self.bob.id, "viewer")
        self.assertEqual(memberships.get_role(self.conn, self.cache, self.ws_id, self.bob.id), "viewer")
        with self.assertRaises(Conflict):
            memberships.add_member(self.conn, self.cache, self.clock, self.ws_id, self.bob.id, "editor")
        with self.assertRaises(ValueError):
            memberships.add_member(self.conn, self.cache, self.clock, self.ws_id, self.ann.id, "guest")

    def test_set_role_invalidates(self):
        memberships.add_member(self.conn, self.cache, self.clock, self.ws_id, self.bob.id, "viewer")
        memberships.get_role(self.conn, self.cache, self.ws_id, self.bob.id)
        memberships.set_role(self.conn, self.cache, self.ws_id, self.bob.id, "admin")
        self.assertEqual(memberships.get_role(self.conn, self.cache, self.ws_id, self.bob.id), "admin")
        with self.assertRaises(NotFound):
            memberships.set_role(self.conn, self.cache, 99, self.bob.id, "admin")

    def test_remove_member_drops_grants(self):
        from docvault import documents, permissions

        memberships.add_member(self.conn, self.cache, self.clock, self.ws_id, self.bob.id, "editor")
        doc = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "Plan")
        permissions.grant(self.conn, self.clock, self.ws_id, doc.id, self.bob.id, permissions.WRITE, self.ann.id)
        memberships.get_role(self.conn, self.cache, self.ws_id, self.bob.id)
        self.assertTrue(memberships.remove_member(self.conn, self.cache, self.ws_id, self.bob.id))
        self.assertEqual(memberships.get_role(self.conn, self.cache, self.ws_id, self.bob.id), memberships.NOT_A_MEMBER)
        self.assertEqual(permissions.list_grants(self.conn, self.ws_id, doc.id), [])
        self.assertFalse(memberships.remove_member(self.conn, self.cache, self.ws_id, self.bob.id))

    def test_listing_and_counting(self):
        memberships.add_member(self.conn, self.cache, self.clock, self.ws_id, self.bob.id, "viewer")
        self.assertEqual([m.user_id for m in memberships.list_members(self.conn, self.ws_id)], [self.ann.id, self.bob.id])
        self.assertEqual([m.user_id for m in memberships.list_members(self.conn, self.ws_id, role="viewer")], [self.bob.id])
        self.assertEqual(memberships.count_role(self.conn, self.ws_id, "owner"), 1)
        self.assertEqual(
            memberships.roles_for_users(self.conn, self.ws_id, [self.bob.id, self.ann.id, 99]),
            {self.ann.id: "owner", self.bob.id: "viewer"},
        )
        self.assertEqual(memberships.roles_for_users(self.conn, self.ws_id, []), {})


if __name__ == "__main__":
    unittest.main()
