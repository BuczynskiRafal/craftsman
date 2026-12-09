import unittest

from docvault import router
from docvault.errors import MethodNotAllowed, NotFound


class RouterTest(unittest.TestCase):
    def test_int_and_str_params(self):
        handler, params = router.match("GET", "/docs/12/revisions/3")
        self.assertEqual(params, {"document_id": 12, "version": 3})
        self.assertEqual(handler.__name__, "get_revision")
        handler, params = router.match("GET", "/docs/by-slug/plan-2")
        self.assertEqual((handler.__name__, params), ("get_document_by_slug", {"slug": "plan-2"}))

    def test_int_segments_reject_non_numbers(self):
        with self.assertRaises(NotFound):
            router.match("GET", "/docs/abc")
        with self.assertRaises(NotFound):
            router.match("GET", "/docs/0")

    def test_method_not_allowed(self):
        with self.assertRaises(MethodNotAllowed) as caught:
            router.match("PUT", "/docs/1")
        self.assertEqual(caught.exception.details["allowed"], ["DELETE", "GET", "PATCH"])

    def test_every_route_is_unique(self):
        keys = [(r.method, r.pattern) for r in router.ROUTES]
        self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__":
    unittest.main()
