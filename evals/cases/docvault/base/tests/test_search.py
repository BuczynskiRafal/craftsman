import unittest

from docvault import documents, permissions, search, tags
from docvault.errors import BadRequest
from docvault.permissions import READ

from .support import RepoTestCase


class ParseQueryTest(unittest.TestCase):
    def test_terms_tags_and_phrases(self):
        query = search.parse_query('Budget tag:Ops "next quarter"')
        self.assertEqual(query.terms, ["budget", "next quarter"])
        self.assertEqual(query.tags, ["ops"])
        self.assertTrue(search.parse_query("   ").empty)

    def test_bad_queries(self):
        with self.assertRaises(BadRequest):
            search.parse_query('"unbalanced')
        with self.assertRaises(BadRequest):
            search.parse_query(" ".join(f"w{i}" for i in range(11)))


class SearchTest(RepoTestCase):
    def setUp(self):
        super().setUp()
        self.ann = self.user("ann@example.com")
        self.bob = self.user("bob@example.com")
        self.budget = self.doc("Budget 2026", "numbers for next quarter")
        self.clock.advance(10)
        self.notes = self.doc("Meeting notes", "budget review, 100% agreed")
        self.clock.advance(10)
        self.other = self.doc("Holiday plan", "beach")

    def doc(self, title, body, owner=None):
        return documents.create_document(self.conn, self.clock, (owner or self.ann).id, title, body)

    def run_search(self, text, user=None, **kwargs):
        return search.search(self.conn, self.cache, (user or self.ann).id, text, **kwargs)

    def test_terms_match_title_or_body(self):
        result = self.run_search("budget")
        self.assertEqual([d.id for d in result.items], [self.notes.id, self.budget.id])
        self.assertEqual(result.total, 2)

    def test_all_terms_must_match(self):
        self.assertEqual([d.id for d in self.run_search("budget quarter").items], [self.budget.id])

    def test_like_wildcards_are_literal(self):
        self.assertEqual([d.id for d in self.run_search("100%").items], [self.notes.id])
        self.assertEqual(self.run_search("_").total, 0)

    def test_tag_filter(self):
        tags.set_tags(self.conn, self.cache, self.other.id, ["travel"])
        self.assertEqual([d.id for d in self.run_search("tag:travel").items], [self.other.id])

    def test_sorting(self):
        titles = [d.title for d in self.run_search("", sort="title").items]
        self.assertEqual(titles, ["Meeting notes", "Holiday plan", "Budget 2026"])
        with self.assertRaises(BadRequest):
            self.run_search("", sort="body; DROP TABLE documents")

    def test_only_readable_documents(self):
        self.assertEqual(self.run_search("budget", user=self.bob).total, 0)
        permissions.grant(self.conn, self.clock, self.budget.id, self.bob.id, READ, self.ann.id)
        self.cache.clear()
        self.assertEqual([d.id for d in self.run_search("budget", user=self.bob).items], [self.budget.id])

    def test_paging(self):
        result = self.run_search("", limit=1, offset=1)
        self.assertEqual([d.id for d in result.items], [self.notes.id])
        self.assertEqual(result.total, 3)

    def test_deleted_documents_are_not_found(self):
        documents.delete_document(self.conn, self.clock, self.notes.id)
        self.assertEqual([d.id for d in self.run_search("budget").items], [self.budget.id])


if __name__ == "__main__":
    unittest.main()
