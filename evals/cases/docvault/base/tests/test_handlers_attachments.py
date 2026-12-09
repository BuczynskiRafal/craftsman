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
        self.doc = self.make_doc(self.ann_token, "Plan")

    def test_upload_download_list_delete(self):
        response = self.upload(self.ann_token, self.doc["id"], "../notes.txt", b"hello", content_type="text/plain")
        self.assertEqual(response["status"], 201, response)
        item = response["body"]
        self.assertEqual((item["filename"], item["size"]), ("notes.txt", 5))
        fetched = self.ok("GET", f"/attachments/{item['id']}", self.ann_token)
        self.assertEqual(base64.b64decode(fetched["content_base64"]), b"hello")
        listed = self.ok("GET", f"/docs/{self.doc['id']}/attachments", self.ann_token)["items"]
        self.assertEqual([a["id"] for a in listed], [item["id"]])
        self.ok("DELETE", f"/attachments/{item['id']}", self.ann_token, status=204)
        self.assertEqual(self.call("GET", f"/attachments/{item['id']}", self.ann_token)["status"], 404)

    def test_others_cannot_see_or_upload(self):
        item = self.upload(self.ann_token, self.doc["id"], "a.txt", b"x")["body"]
        self.assertEqual(self.call("GET", f"/attachments/{item['id']}", self.bob_token)["status"], 404)
        self.assertEqual(self.upload(self.bob_token, self.doc["id"], "b.txt", b"x")["status"], 404)

    def test_bad_content(self):
        response = self.call("POST", f"/docs/{self.doc['id']}/attachments", self.ann_token,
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
        result = self.ok("POST", f"/docs/{self.doc['id']}/export", self.ann_token, status=201)
        self.assertEqual(result["count"], 2)
        self.assertTrue(result["path"].startswith(os.path.realpath(self.config.export_root)))
        self.assertTrue(os.path.isfile(os.path.join(result["path"], "a (2).txt")))
        self.assertEqual(self.call("POST", f"/docs/{self.doc['id']}/export", self.bob_token)["status"], 404)

    def test_mb_constant(self):
        self.assertEqual(MB, 1048576)


if __name__ == "__main__":
    unittest.main()
