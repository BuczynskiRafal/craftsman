import unittest

from docvault import router
from docvault.errors import MethodNotAllowed, NotFound


class RouterTest(unittest.TestCase):
    def test_int_and_str_params(self):
        handler, params = router.match("GET", "/w/acme/docs/12/revisions/3")
        self.assertEqual(params, {"workspace": "acme", "document_id": 12, "version": 3})
        self.assertEqual(handler.__name__, "get_revision")
        handler, params = router.match("GET", "/w/acme/docs/by-slug/plan-2")
        self.assertEqual((handler.__name__, params), ("get_document_by_slug", {"workspace": "acme", "slug": "plan-2"}))

    def test_int_segments_reject_non_numbers(self):
        with self.assertRaises(NotFound):
            router.match("GET", "/w/acme/docs/abc")
        with self.assertRaises(NotFound):
            router.match("GET", "/w/acme/docs/0")
        with self.assertRaises(NotFound):
            router.match("GET", "/docs/1")

    def test_method_not_allowed(self):
        with self.assertRaises(MethodNotAllowed) as caught:
            router.match("PUT", "/w/acme/docs/1")
        self.assertEqual(caught.exception.details["allowed"], ["DELETE", "GET", "PATCH"])

    def test_every_route_is_unique(self):
        keys = [(r.method, r.pattern) for r in router.ROUTES]
        self.assertEqual(len(keys), len(set(keys)))


    def test_workspace_routes(self):
        handler, params = router.match("DELETE", "/w/acme/members/7")
        self.assertEqual((handler.__name__, params), ("remove_member", {"workspace": "acme", "user_id": 7}))
        handler, params = router.match("POST", "/w/acme/export")
        self.assertEqual((handler.__name__, params), ("export_workspace", {"workspace": "acme"}))
        handler, _ = router.match("GET", "/w/acme")
        self.assertEqual(handler.__name__, "get_workspace")

    def test_every_workspace_route_takes_the_workspace(self):
        for route in router.ROUTES:
            if route.pattern.startswith("/w/"):
                self.assertIn("workspace", route.regex.groupindex, route.pattern)

if __name__ == "__main__":
    unittest.main()
