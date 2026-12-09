import unittest
from unittest import mock

from .support import PASSWORD, AppTestCase


class UserHandlersTest(AppTestCase):
    def setUp(self):
        super().setUp()
        self.admin, self.admin_token = self.user_and_token("root@example.com", is_admin=True)

    def test_login_errors(self):
        self.make_user("ann@example.com")
        self.assertEqual(self.call("POST", "/login", body={"email": "ann@example.com", "password": "x"})["status"], 401)
        self.assertEqual(self.call("POST", "/login", body={"email": "ann@example.com"})["status"], 400)
        self.assertEqual(self.call("POST", "/login", body={"email": "bad", "password": PASSWORD})["status"], 400)

    def test_admin_creates_users(self):
        created = self.ok("POST", "/users", self.admin_token, status=201,
                          body={"email": "Ann@Example.com", "name": "Ann", "password": "long enough"})
        self.assertEqual(created["email"], "ann@example.com")
        self.login("ann@example.com", "long enough")
        listed = self.ok("GET", "/users", self.admin_token)["items"]
        self.assertEqual([u["email"] for u in listed], ["root@example.com", "ann@example.com"])
        duplicate = self.call("POST", "/users", self.admin_token,
                              body={"email": "ann@example.com", "name": "Ann", "password": "long enough"})
        self.assertEqual(duplicate["status"], 409)

    def test_non_admin_cannot_manage_users(self):
        _, token = self.user_and_token("ann@example.com")
        self.assertEqual(self.call("GET", "/users", token)["status"], 403)
        self.assertEqual(self.call("POST", "/users", token, body={})["status"], 403)

    def test_me_and_logout(self):
        me = self.ok("GET", "/me", self.admin_token)
        self.assertEqual((me["email"], me["is_admin"]), ("root@example.com", True))
        self.assertEqual([(w["slug"], w["role"]) for w in me["workspaces"]], [("default", "editor")])
        self.assertNotIn("password_hash", me)
        self.ok("POST", "/logout", self.admin_token, status=204)
        self.assertEqual(self.call("GET", "/me", self.admin_token)["status"], 401)

    def test_unknown_route_and_method(self):
        self.assertEqual(self.call("GET", "/nope")["status"], 404)
        self.assertEqual(self.call("PUT", "/login")["status"], 405)

    def test_unexpected_errors_become_500(self):
        response = self.call("POST", "/login", body=["not", "a", "dict"])
        self.assertEqual(response["status"], 400)

        def broken(app, request):
            raise RuntimeError("boom")

        with mock.patch("docvault.router.match", return_value=(broken, {})):
            with self.assertLogs("docvault", "ERROR"):
                response = self.call("GET", "/me")
        self.assertEqual(response, {"status": 500, "body": {"error": "internal", "message": "internal error"}})

if __name__ == "__main__":
    unittest.main()
