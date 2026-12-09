import unittest

from .support import AppTestCase


class DocumentHandlersTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.ann, self.ann_token = self.user_and_token("ann@example.com")
        self.bob, self.bob_token = self.user_and_token("bob@example.com")

    def test_requires_login(self):
        self.assertEqual(self.call("GET", "/w/default/docs")["status"], 401)
        self.assertEqual(self.call("GET", "/w/default/docs", "not-a-token")["status"], 401)

    def test_create_and_get(self):
        doc = self.make_doc(self.ann_token, "Plan", "body", tags=["Ops"])
        self.assertEqual((doc["access"], doc["tags"], doc["slug"]), ("owner", ["ops"], "plan"))
        fetched = self.ok("GET", f"/w/default/docs/{doc['id']}", self.ann_token)
        self.assertEqual(fetched["body"], "body")

    def test_create_validates(self):
        response = self.call("POST", "/w/default/docs", self.ann_token, body={"title": ""})
        self.assertEqual((response["status"], response["body"]["details"]["field"]), (400, "title"))
        response = self.call("POST", "/w/default/docs", self.ann_token, body={"title": "x", "visibility": "public"})
        self.assertEqual(response["status"], 400)

    def test_private_document_is_not_found_for_others(self):
        doc = self.make_doc(self.ann_token, "Secret")
        self.assertEqual(self.call("GET", f"/w/default/docs/{doc['id']}", self.bob_token)["status"], 404)
        self.assertEqual(self.call("GET", "/w/default/docs/by-slug/secret", self.bob_token)["status"], 404)

    def test_get_by_slug(self):
        doc = self.make_doc(self.ann_token, "Release Notes", visibility="shared")
        fetched = self.ok("GET", "/w/default/docs/by-slug/release-notes", self.bob_token)
        self.assertEqual((fetched["id"], fetched["access"]), (doc["id"], "read"))

    def test_update_with_version(self):
        doc = self.make_doc(self.ann_token, "Plan", "v1")
        updated = self.ok("PATCH", f"/w/default/docs/{doc['id']}", self.ann_token, body={"version": 1, "body": "v2"})
        self.assertEqual(updated["version"], 2)
        stale = self.call("PATCH", f"/w/default/docs/{doc['id']}", self.ann_token, body={"version": 1, "body": "v3"})
        self.assertEqual((stale["status"], stale["body"]["details"]["current_version"]), (409, 2))
        nothing = self.call("PATCH", f"/w/default/docs/{doc['id']}", self.ann_token, body={"version": 2})
        self.assertEqual(nothing["status"], 400)

    def test_list_shows_readable_documents(self):
        self.make_doc(self.ann_token, "Private")
        shared = self.make_doc(self.ann_token, "Shared", visibility="shared")
        own = self.make_doc(self.bob_token, "Bob's")
        items = self.ok("GET", "/w/default/docs", self.bob_token)["items"]
        self.assertEqual([d["id"] for d in items], [shared["id"], own["id"]])
        mine = self.ok("GET", "/w/default/docs", self.bob_token, query={"mine": "1"})["items"]
        self.assertEqual([d["id"] for d in mine], [own["id"]])

    def test_grant_write_then_revoke(self):
        doc = self.make_doc(self.ann_token, "Plan")
        self.ok("POST", f"/w/default/docs/{doc['id']}/grants", self.ann_token, status=201,
                body={"user_id": self.bob.id, "level": "write"})
        self.ok("PATCH", f"/w/default/docs/{doc['id']}", self.bob_token, body={"version": 1, "title": "Plan B"})
        grants = self.ok("GET", f"/w/default/docs/{doc['id']}/grants", self.ann_token)["items"]
        self.assertEqual([(g["user_id"], g["level"]) for g in grants], [(self.bob.id, "write")])
        self.ok("DELETE", f"/w/default/docs/{doc['id']}/grants/{self.bob.id}", self.ann_token, status=204)
        self.assertEqual(self.call("GET", f"/w/default/docs/{doc['id']}", self.bob_token)["status"], 404)
        self.assertEqual(self.call("DELETE", f"/w/default/docs/{doc['id']}/grants/{self.bob.id}", self.ann_token)["status"], 404)

    def test_grant_validation(self):
        doc = self.make_doc(self.ann_token, "Plan")
        path = f"/w/default/docs/{doc['id']}/grants"
        self.assertEqual(self.call("POST", path, self.ann_token, body={"user_id": self.ann.id, "level": "read"})["status"], 400)
        self.assertEqual(self.call("POST", path, self.ann_token, body={"user_id": 999, "level": "read"})["status"], 400)
        self.assertEqual(self.call("POST", path, self.ann_token, body={"user_id": self.bob.id, "level": "owner"})["status"], 400)
        self.assertEqual(self.call("POST", path, self.bob_token, body={"user_id": self.bob.id, "level": "read"})["status"], 404)

    def test_read_grant_cannot_write(self):
        doc = self.make_doc(self.ann_token, "Plan")
        self.ok("POST", f"/w/default/docs/{doc['id']}/grants", self.ann_token, status=201,
                body={"user_id": self.bob.id, "level": "read"})
        response = self.call("PATCH", f"/w/default/docs/{doc['id']}", self.bob_token, body={"version": 1, "body": "x"})
        self.assertEqual(response["status"], 403)

    def test_visibility_change_takes_effect_immediately(self):
        doc = self.make_doc(self.ann_token, "Plan", visibility="shared")
        self.ok("GET", f"/w/default/docs/{doc['id']}", self.bob_token)
        self.ok("PATCH", f"/w/default/docs/{doc['id']}", self.ann_token, body={"version": 1, "visibility": "private"})
        self.assertEqual(self.call("GET", f"/w/default/docs/{doc['id']}", self.bob_token)["status"], 404)

    def test_only_owner_changes_visibility(self):
        doc = self.make_doc(self.ann_token, "Plan")
        self.ok("POST", f"/w/default/docs/{doc['id']}/grants", self.ann_token, status=201,
                body={"user_id": self.bob.id, "level": "write"})
        response = self.call("PATCH", f"/w/default/docs/{doc['id']}", self.bob_token, body={"version": 1, "visibility": "shared"})
        self.assertEqual(response["status"], 400)

    def test_delete_and_restore(self):
        doc = self.make_doc(self.ann_token, "Plan", visibility="shared")
        self.assertEqual(self.call("DELETE", f"/w/default/docs/{doc['id']}", self.bob_token)["status"], 403)
        self.ok("DELETE", f"/w/default/docs/{doc['id']}", self.ann_token, status=204)
        self.assertEqual(self.call("GET", f"/w/default/docs/{doc['id']}", self.ann_token)["status"], 404)
        restored = self.ok("POST", f"/w/default/docs/{doc['id']}/restore", self.ann_token)
        self.assertNotIn("deleted_at", restored)

    def test_revisions(self):
        doc = self.make_doc(self.ann_token, "Plan", "a\nb")
        self.ok("PATCH", f"/w/default/docs/{doc['id']}", self.ann_token, body={"version": 1, "body": "a\nc\nd"})
        revs = self.ok("GET", f"/w/default/docs/{doc['id']}/revisions", self.ann_token)["items"]
        self.assertEqual([r["version"] for r in revs], [2, 1])
        first = self.ok("GET", f"/w/default/docs/{doc['id']}/revisions/1", self.ann_token)
        self.assertEqual(first["diff_to_current"], {"added": 2, "removed": 1})
        self.assertEqual(self.call("GET", f"/w/default/docs/{doc['id']}/revisions/9", self.ann_token)["status"], 404)

    def test_tags_and_popular(self):
        a = self.make_doc(self.ann_token, "A")
        b = self.make_doc(self.ann_token, "B")
        self.ok("PUT", f"/w/default/docs/{a['id']}/tags", self.ann_token, body={"tags": ["ops", "q3"]})
        self.ok("PUT", f"/w/default/docs/{b['id']}/tags", self.ann_token, body={"tags": ["ops"]})
        popular = self.ok("GET", "/w/default/tags/popular", self.ann_token, query={"limit": "1"})["items"]
        self.assertEqual(popular, [{"tag": "ops", "uses": 2}])

    def test_audit_trail(self):
        admin, admin_token = self.user_and_token("root@example.com", is_admin=True)
        doc = self.make_doc(self.ann_token, "Plan")
        self.ok("DELETE", f"/w/default/docs/{doc['id']}", self.ann_token, status=204)
        entries = self.ok("GET", "/audit", admin_token, query={"actor": str(self.ann.id)})["items"]
        self.assertEqual([e["action"] for e in entries], ["document.delete", "document.create", "login"])
        self.assertEqual(self.call("GET", "/audit", self.ann_token)["status"], 403)



class WorkspaceIsolationTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.ann, self.ann_token = self.user_and_token("ann@example.com")
        self.bob, self.bob_token = self.user_and_token("bob@example.com")
        self.make_workspace(self.ann_token, "acme")

    def test_non_members_do_not_see_the_workspace(self):
        doc = self.make_doc(self.ann_token, "Plan", visibility="shared", workspace="acme")
        self.assertEqual(self.call("GET", "/w/acme/docs", self.bob_token)["status"], 404)
        self.assertEqual(self.call("GET", f"/w/acme/docs/{doc['id']}", self.bob_token)["status"], 404)
        self.assertEqual(self.call("GET", "/w/nowhere/docs", self.bob_token)["status"], 404)

    def test_document_ids_do_not_cross_workspaces(self):
        doc = self.make_doc(self.ann_token, "Plan", workspace="acme")
        self.assertEqual(self.call("GET", f"/w/default/docs/{doc['id']}", self.ann_token)["status"], 404)
        response = self.call("PATCH", f"/w/default/docs/{doc['id']}", self.ann_token, body={"version": 1, "body": "x"})
        self.assertEqual(response["status"], 404)
        self.assertEqual(self.ok("GET", f"/w/acme/docs/{doc['id']}", self.ann_token)["workspace_id"], doc["workspace_id"])

    def test_lists_are_per_workspace(self):
        self.make_doc(self.ann_token, "Here")
        self.make_doc(self.ann_token, "There", workspace="acme")
        self.assertEqual([d["title"] for d in self.ok("GET", "/w/default/docs", self.ann_token)["items"]], ["Here"])
        self.assertEqual([d["title"] for d in self.ok("GET", "/w/acme/docs", self.ann_token)["items"]], ["There"])

    def test_viewers_cannot_create_documents(self):
        self.add_member(self.ann_token, "acme", self.bob, "viewer")
        response = self.call("POST", "/w/acme/docs", self.bob_token, body={"title": "Nope"})
        self.assertEqual(response["status"], 403)

    def test_workspace_admin_manages_every_document(self):
        doc = self.make_doc(self.bob_token, "Bob's draft")
        _, carol_token = self.user_and_token("carol@example.com", role="admin")
        self.ok("DELETE", f"/w/default/docs/{doc['id']}", carol_token, status=204)

    def test_grants_only_to_members(self):
        doc = self.make_doc(self.ann_token, "Plan", workspace="acme")
        response = self.call("POST", f"/w/acme/docs/{doc['id']}/grants", self.ann_token,
                             body={"user_id": self.bob.id, "level": "read"})
        self.assertEqual(response["status"], 400)

    def test_audit_entries_carry_the_workspace(self):
        doc = self.make_doc(self.ann_token, "Plan", workspace="acme")
        entries = self.ok("GET", "/w/acme/audit", self.ann_token)["items"]
        self.assertEqual([(e["action"], e["target"]) for e in entries][:1], [("document.create", f"document:{doc['id']}")])
        self.assertTrue(all(e["workspace_id"] == doc["workspace_id"] for e in entries))
        self.assertEqual(self.call("GET", "/w/acme/audit", self.bob_token)["status"], 404)

if __name__ == "__main__":
    unittest.main()
