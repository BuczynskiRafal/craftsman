import unittest

from .support import AppTestCase


class SearchHandlerTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.ann, self.ann_token = self.user_and_token("ann@example.com")
        self.bob, self.bob_token = self.user_and_token("bob@example.com")
        self.make_doc(self.ann_token, "Budget", "the numbers", tags=["finance"])
        self.clock.advance(5)
        self.make_doc(self.ann_token, "Notes", "budget meeting", visibility="shared")

    def test_search_with_snippets(self):
        result = self.ok("GET", "/w/default/search", self.ann_token, query={"q": "budget"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes", "Budget"])
        self.assertEqual(result["items"][0]["snippet"], "budget meeting")
        self.assertEqual(result["total"], 2)

    def test_other_users_see_shared_only(self):
        result = self.ok("GET", "/w/default/search", self.bob_token, query={"q": "budget"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes"])

    def test_tag_and_sort(self):
        result = self.ok("GET", "/w/default/search", self.ann_token, query={"q": "tag:finance"})
        self.assertEqual([d["title"] for d in result["items"]], ["Budget"])
        result = self.ok("GET", "/w/default/search", self.ann_token, query={"sort": "title"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes", "Budget"])
        result = self.ok("GET", "/w/default/search", self.ann_token, query={"sort": "title", "order": "asc"})
        self.assertEqual([d["title"] for d in result["items"]], ["Budget", "Notes"])
        self.assertEqual(self.call("GET", "/w/default/search", self.ann_token, query={"sort": "id"})["status"], 400)
        self.assertEqual(self.call("GET", "/w/default/search", self.ann_token, query={"order": "up"})["status"], 400)

    def test_paging_params_are_validated(self):
        self.assertEqual(self.call("GET", "/w/default/search", self.ann_token, query={"limit": "0"})["status"], 400)
        result = self.ok("GET", "/w/default/search", self.ann_token, query={"limit": "1", "offset": "1"})
        self.assertEqual([d["title"] for d in result["items"]], ["Budget"])


    def test_workspace_default_order(self):
        _, owner_token = self.user_and_token("root@example.com", role="owner")
        self.ok("PATCH", "/w/default/settings", owner_token,
                body={"settings": {"search_sort": "title", "search_order": "asc"}})
        result = self.ok("GET", "/w/default/search", self.ann_token)
        self.assertEqual([d["title"] for d in result["items"]], ["Budget", "Notes"])
        result = self.ok("GET", "/w/default/search", self.ann_token, query={"order": "desc"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes", "Budget"])

    def test_search_is_per_workspace(self):
        self.make_workspace(self.ann_token, "acme")
        self.make_doc(self.ann_token, "Budget elsewhere", workspace="acme")
        result = self.ok("GET", "/w/acme/search", self.ann_token, query={"q": "budget"})
        self.assertEqual([d["title"] for d in result["items"]], ["Budget elsewhere"])
        self.assertEqual(self.call("GET", "/w/acme/search", self.bob_token, query={"q": "budget"})["status"], 404)

if __name__ == "__main__":
    unittest.main()
