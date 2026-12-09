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
        result = self.ok("GET", "/search", self.ann_token, query={"q": "budget"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes", "Budget"])
        self.assertEqual(result["items"][0]["snippet"], "budget meeting")
        self.assertEqual(result["total"], 2)

    def test_other_users_see_shared_only(self):
        result = self.ok("GET", "/search", self.bob_token, query={"q": "budget"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes"])

    def test_tag_and_sort(self):
        result = self.ok("GET", "/search", self.ann_token, query={"q": "tag:finance"})
        self.assertEqual([d["title"] for d in result["items"]], ["Budget"])
        result = self.ok("GET", "/search", self.ann_token, query={"sort": "title"})
        self.assertEqual([d["title"] for d in result["items"]], ["Notes", "Budget"])
        self.assertEqual(self.call("GET", "/search", self.ann_token, query={"sort": "id"})["status"], 400)

    def test_paging_params_are_validated(self):
        self.assertEqual(self.call("GET", "/search", self.ann_token, query={"limit": "0"})["status"], 400)
        result = self.ok("GET", "/search", self.ann_token, query={"limit": "1", "offset": "1"})
        self.assertEqual([d["title"] for d in result["items"]], ["Budget"])


if __name__ == "__main__":
    unittest.main()
