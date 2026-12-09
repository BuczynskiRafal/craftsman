import unittest

from docvault import documents, tags

from .support import RepoTestCase


class TagsTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")
        self.a = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "A")
        self.b = documents.create_document(self.conn, self.clock, self.ws_id, self.ann.id, "B")

    def test_set_replaces_tags(self):
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops", "q3"])
        self.assertEqual(tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["q3", "legal"]), ["legal", "q3"])
        self.assertEqual(tags.get_tags(self.conn, self.a.id), ["legal", "q3"])

    def test_tags_for_documents(self):
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops"])
        result = tags.tags_for_documents(self.conn, [self.a.id, self.b.id])
        self.assertEqual(result, {self.a.id: ["ops"], self.b.id: []})
        self.assertEqual(tags.tags_for_documents(self.conn, []), {})

    def test_documents_with_tag_skips_deleted(self):
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops"])
        tags.set_tags(self.conn, self.cache, self.ws_id, self.b.id, ["ops"])
        documents.delete_document(self.conn, self.clock, self.ws_id, self.b.id)
        self.assertEqual(tags.documents_with_tag(self.conn, self.ws_id, "ops"), [self.a.id])

    def test_popular_tags_are_cached_and_invalidated(self):
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops", "q3"])
        tags.set_tags(self.conn, self.cache, self.ws_id, self.b.id, ["ops"])
        self.assertEqual(tags.popular_tags(self.conn, self.cache, self.ws_id), [{"tag": "ops", "uses": 2}, {"tag": "q3", "uses": 1}])
        self.conn.execute("DELETE FROM tags")
        self.assertEqual(len(tags.popular_tags(self.conn, self.cache, self.ws_id)), 2)
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["new"])
        self.assertEqual(tags.popular_tags(self.conn, self.cache, self.ws_id), [{"tag": "new", "uses": 1}])

    def test_popular_tags_limit_has_its_own_entry(self):
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops", "q3"])
        self.assertEqual(len(tags.popular_tags(self.conn, self.cache, self.ws_id, 1)), 1)
        self.assertEqual(len(tags.popular_tags(self.conn, self.cache, self.ws_id, 5)), 2)

    def test_cached_result_is_not_shared(self):
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops"])
        first = tags.popular_tags(self.conn, self.cache, self.ws_id)
        first[0]["uses"] = 99
        self.assertEqual(tags.popular_tags(self.conn, self.cache, self.ws_id)[0]["uses"], 1)


    def test_documents_with_tag_is_per_workspace(self):
        other = self.workspace("acme", self.ann)
        elsewhere = documents.create_document(self.conn, self.clock, other.id, self.ann.id, "C")
        tags.set_tags(self.conn, self.cache, self.ws_id, self.a.id, ["ops"])
        tags.set_tags(self.conn, self.cache, other.id, elsewhere.id, ["ops"])
        self.assertEqual(tags.documents_with_tag(self.conn, self.ws_id, "ops"), [self.a.id])
        self.assertEqual(tags.documents_with_tag(self.conn, other.id, "ops"), [elsewhere.id])

if __name__ == "__main__":
    unittest.main()
