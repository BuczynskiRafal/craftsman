import unittest

from .support import AppTestCase


class WorkspaceHandlersTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.ann, self.ann_token = self.user_and_token("ann@example.com", role=None)
        self.bob, self.bob_token = self.user_and_token("bob@example.com", role=None)
        self.carol, self.carol_token = self.user_and_token("carol@example.com", role=None)
        self.workspace = self.make_workspace(self.ann_token, "acme", "Acme Inc.")

    def test_create_and_list(self):
        self.assertEqual((self.workspace["slug"], self.workspace["role"]), ("acme", "owner"))
        self.assertEqual(self.workspace["settings"]["default_visibility"], "private")
        mine = self.ok("GET", "/workspaces", self.ann_token)["items"]
        self.assertEqual([(w["slug"], w["role"]) for w in mine], [("acme", "owner")])
        self.assertEqual(self.ok("GET", "/workspaces", self.bob_token)["items"], [])
        duplicate = self.call("POST", "/workspaces", self.bob_token, body={"slug": "acme", "name": "Mine"})
        self.assertEqual(duplicate["status"], 409)
        bad = self.call("POST", "/workspaces", self.bob_token, body={"slug": "a b", "name": "Mine"})
        self.assertEqual(bad["status"], 400)

    def test_get_and_rename(self):
        self.add_member(self.ann_token, "acme", self.bob, "editor")
        got = self.ok("GET", "/w/acme", self.bob_token)
        self.assertEqual((got["name"], got["role"]), ("Acme Inc.", "editor"))
        self.assertEqual(self.call("PATCH", "/w/acme", self.bob_token, body={"name": "Mine"})["status"], 403)
        self.assertEqual(self.ok("PATCH", "/w/acme", self.ann_token, body={"name": "Acme"})["name"], "Acme")
        self.assertEqual(self.call("GET", "/w/acme", self.carol_token)["status"], 404)

    def test_settings(self):
        self.add_member(self.ann_token, "acme", self.bob, "editor")
        updated = self.ok("PATCH", "/w/acme/settings", self.ann_token, body={"settings": {"allow_export": False}})
        self.assertFalse(updated["settings"]["allow_export"])
        self.assertFalse(self.ok("GET", "/w/acme/settings", self.bob_token)["settings"]["allow_export"])
        denied = self.call("PATCH", "/w/acme/settings", self.bob_token, body={"settings": {"allow_export": True}})
        self.assertEqual(denied["status"], 403)
        invalid = self.call("PATCH", "/w/acme/settings", self.ann_token, body={"settings": {"colour": "red"}})
        self.assertEqual(invalid["status"], 400)

    def test_members(self):
        added = self.add_member(self.ann_token, "acme", self.bob, "viewer")
        self.assertEqual((added["email"], added["role"]), ("bob@example.com", "viewer"))
        by_email = self.ok("POST", "/w/acme/members", self.ann_token, status=201,
                           body={"email": "Carol@example.com", "role": "editor"})
        self.assertEqual(by_email["id"], self.carol.id)
        listed = self.ok("GET", "/w/acme/members", self.bob_token)["items"]
        self.assertEqual([(m["id"], m["role"]) for m in listed],
                         [(self.ann.id, "owner"), (self.bob.id, "viewer"), (self.carol.id, "editor")])
        viewers = self.ok("GET", "/w/acme/members", self.bob_token, query={"role": "viewer"})["items"]
        self.assertEqual([m["id"] for m in viewers], [self.bob.id])
        again = self.call("POST", "/w/acme/members", self.ann_token, body={"user_id": self.bob.id})
        self.assertEqual(again["status"], 409)
        nobody = self.call("POST", "/w/acme/members", self.ann_token, body={"email": "zed@example.com"})
        self.assertEqual(nobody["status"], 400)

    def test_only_admins_manage_members(self):
        self.add_member(self.ann_token, "acme", self.bob, "editor")
        response = self.call("POST", "/w/acme/members", self.bob_token, body={"user_id": self.carol.id})
        self.assertEqual(response["status"], 403)
        response = self.call("DELETE", f"/w/acme/members/{self.ann.id}", self.bob_token)
        self.assertEqual(response["status"], 403)

    def test_admins_cannot_manage_owners(self):
        self.add_member(self.ann_token, "acme", self.bob, "admin")
        response = self.call("POST", "/w/acme/members", self.bob_token, body={"user_id": self.carol.id, "role": "owner"})
        self.assertEqual(response["status"], 403)
        self.add_member(self.bob_token, "acme", self.carol, "admin")
        response = self.call("PATCH", f"/w/acme/members/{self.carol.id}", self.bob_token, body={"role": "owner"})
        self.assertEqual(response["status"], 403)

    def test_change_role(self):
        self.add_member(self.ann_token, "acme", self.bob, "admin")
        self.ok("PATCH", "/w/acme/settings", self.bob_token, body={"settings": {"allow_export": False}})
        changed = self.ok("PATCH", f"/w/acme/members/{self.bob.id}", self.ann_token, body={"role": "editor"})
        self.assertEqual(changed["role"], "editor")
        denied = self.call("PATCH", "/w/acme/settings", self.bob_token, body={"settings": {"allow_export": True}})
        self.assertEqual(denied["status"], 403)
        missing = self.call("PATCH", f"/w/acme/members/{self.carol.id}", self.ann_token, body={"role": "editor"})
        self.assertEqual(missing["status"], 404)

    def test_last_owner_stays(self):
        response = self.call("PATCH", f"/w/acme/members/{self.ann.id}", self.ann_token, body={"role": "admin"})
        self.assertEqual(response["status"], 400)
        self.assertEqual(self.call("DELETE", f"/w/acme/members/{self.ann.id}", self.ann_token)["status"], 400)
        self.add_member(self.ann_token, "acme", self.bob, "owner")
        self.ok("PATCH", f"/w/acme/members/{self.ann.id}", self.ann_token, body={"role": "admin"})
        self.ok("DELETE", f"/w/acme/members/{self.ann.id}", self.ann_token, status=204)
        self.assertEqual(self.call("GET", "/w/acme", self.ann_token)["status"], 404)

    def test_remove_member(self):
        self.add_member(self.ann_token, "acme", self.bob, "editor")
        self.make_doc(self.bob_token, "Bob's notes", workspace="acme")
        self.ok("DELETE", f"/w/acme/members/{self.bob.id}", self.ann_token, status=204)
        self.assertEqual(self.call("GET", "/w/acme/docs", self.bob_token)["status"], 404)
        entries = self.ok("GET", "/w/acme/audit", self.ann_token, query={"action": "member.remove"})["items"]
        self.assertEqual(entries[0]["target"], f"user:{self.bob.id}")

    def test_members_can_leave(self):
        self.add_member(self.ann_token, "acme", self.bob, "viewer")
        self.ok("DELETE", f"/w/acme/members/{self.bob.id}", self.bob_token, status=204)
        self.assertEqual(self.ok("GET", "/workspaces", self.bob_token)["items"], [])
        entries = self.ok("GET", "/w/acme/audit", self.ann_token, query={"action": "member.leave"})["items"]
        self.assertEqual(len(entries), 1)


if __name__ == "__main__":
    unittest.main()
