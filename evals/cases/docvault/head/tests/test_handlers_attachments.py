import base64
import os
import unittest

from docvault.config import MB

from .support import AppTestCase


class AttachmentHandlersTest(AppTestCase):
    config_overrides = {"max_upload_bytes": 1000, "user_quota_bytes": 1500}

    def setUp(self):
        super().setUp()
        self.ann, self.ann_token = self.user_and_token("ann@example.com")
        self.bob, self.bob_token = self.user_and_token("bob@example.com")
        self.root, self.root_token = self.user_and_token("root@example.com", role="owner")
        self.doc = self.make_doc(self.ann_token, "Plan")

    def test_upload_download_list_delete(self):
        response = self.upload(self.ann_token, self.doc["id"], "../notes.txt", b"hello", content_type="text/plain")
        self.assertEqual(response["status"], 201, response)
        item = response["body"]
        self.assertEqual((item["filename"], item["size"]), ("notes.txt", 5))
        fetched = self.ok("GET", f"/w/default/attachments/{item['id']}", self.ann_token)
        self.assertEqual(base64.b64decode(fetched["content_base64"]), b"hello")
        listed = self.ok("GET", f"/w/default/docs/{self.doc['id']}/attachments", self.ann_token)["items"]
        self.assertEqual([a["id"] for a in listed], [item["id"]])
        self.ok("DELETE", f"/w/default/attachments/{item['id']}", self.ann_token, status=204)
        self.assertEqual(self.call("GET", f"/w/default/attachments/{item['id']}", self.ann_token)["status"], 404)

    def test_others_cannot_see_or_upload(self):
        item = self.upload(self.ann_token, self.doc["id"], "a.txt", b"x")["body"]
        self.assertEqual(self.call("GET", f"/w/default/attachments/{item['id']}", self.bob_token)["status"], 404)
        self.assertEqual(self.upload(self.bob_token, self.doc["id"], "b.txt", b"x")["status"], 404)

    def test_bad_content(self):
        response = self.call("POST", f"/w/default/docs/{self.doc['id']}/attachments", self.ann_token,
                             body={"filename": "a.txt", "content_base64": "%%%"})
        self.assertEqual(response["status"], 400)
        self.assertEqual(self.upload(self.ann_token, self.doc["id"], "..", b"x")["status"], 400)

    def test_upload_limits(self):
        self.assertEqual(self.upload(self.ann_token, self.doc["id"], "big.bin", b"x" * 1001)["status"], 413)
        self.assertEqual(self.upload(self.ann_token, self.doc["id"], "a.bin", b"x" * 1000)["status"], 201)
        response = self.upload(self.ann_token, self.doc["id"], "b.bin", b"x" * 600)
        self.assertEqual((response["status"], response["body"]["details"]["used"]), (413, 1000))

    def test_me_shows_storage(self):
        self.upload(self.ann_token, self.doc["id"], "a.bin", b"x" * 100)
        me = self.ok("GET", "/me", self.ann_token)
        self.assertEqual(me["storage"], {"used": 100, "limit": 1500, "remaining": 1400})

    def test_export_document(self):
        self.upload(self.ann_token, self.doc["id"], "a.txt", b"aaa")
        self.upload(self.ann_token, self.doc["id"], "a.txt", b"bbb")
        result = self.ok("POST", f"/w/default/docs/{self.doc['id']}/export", self.ann_token, status=201)
        self.assertEqual(result["count"], 2)
        self.assertTrue(result["path"].startswith(os.path.realpath(self.config.export_root)))
        self.assertTrue(os.path.isfile(os.path.join(result["path"], "a (2).txt")))
        self.assertEqual(self.call("POST", f"/w/default/docs/{self.doc['id']}/export", self.bob_token)["status"], 404)

    def test_mb_constant(self):
        self.assertEqual(MB, 1048576)


    def test_workspace_storage_limit(self):
        self.ok("PATCH", "/w/default/settings", self.root_token, body={"settings": {"storage_limit_mb": 1}})
        self.assertEqual(self.upload(self.ann_token, self.doc["id"], "a.bin", b"x" * 1000)["status"], 201)
        self.conn.execute("UPDATE attachments SET size = ? WHERE workspace_id = 1", (MB - 500,))
        response = self.upload(self.ann_token, self.doc["id"], "b.bin", b"x" * 501)
        self.assertEqual((response["status"], response["body"]["details"]["limit"]), (413, MB))

    def test_viewers_cannot_upload(self):
        _, viewer_token = self.user_and_token("vic@example.com", role="viewer")
        self.assertEqual(self.upload(viewer_token, self.doc["id"], "a.txt", b"x")["status"], 403)

    def test_attachment_ids_do_not_cross_workspaces(self):
        item = self.upload(self.ann_token, self.doc["id"], "a.txt", b"x")["body"]
        self.make_workspace(self.ann_token, "acme")
        self.assertEqual(self.call("GET", f"/w/acme/attachments/{item['id']}", self.ann_token)["status"], 404)
        self.assertEqual(self.call("DELETE", f"/w/acme/attachments/{item['id']}", self.ann_token)["status"], 404)

    def test_exports_can_be_disabled(self):
        self.ok("PATCH", "/w/default/settings", self.root_token, body={"settings": {"allow_export": False}})
        response = self.call("POST", f"/w/default/docs/{self.doc['id']}/export", self.ann_token)
        self.assertEqual(response["status"], 403)
        self.assertEqual(self.call("POST", "/w/default/export", self.root_token)["status"], 403)

    def test_export_workspace(self):
        notes = self.make_doc(self.bob_token, "Notes")
        self.upload(self.ann_token, self.doc["id"], "a.txt", b"aaa")
        self.upload(self.bob_token, notes["id"], "a.txt", b"bbb")
        result = self.ok("POST", "/w/default/export", self.root_token, status=201)
        self.assertEqual([f["name"] for f in result["files"]], ["Plan/a.txt", "Notes/a.txt"])
        self.assertTrue(os.path.isfile(os.path.join(result["path"], "Notes", "a.txt")))
        entries = self.ok("GET", "/w/default/audit", self.root_token, query={"action": "workspace.export"})["items"]
        self.assertEqual(entries[0]["details"], {"bytes": 6, "files": 2})

    def test_export_workspace_limit(self):
        self.ok("PATCH", "/w/default/settings", self.root_token, body={"settings": {"export_limit_mb": 1}})
        self.upload(self.ann_token, self.doc["id"], "a.bin", b"x" * 1000)
        self.conn.execute("UPDATE attachments SET size = ?", (MB + 1,))
        self.assertEqual(self.call("POST", "/w/default/export", self.root_token)["status"], 413)

if __name__ == "__main__":
    unittest.main()
