import unittest

from authsvc.errors import PermissionDenied, ValidationError
from authsvc.roles import ALL_PERMISSIONS, ROLE_PERMISSIONS
from tests.helpers import add_user, make_service


class RolesTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.user = add_user(self.svc, "alice")

    def test_default_role(self):
        self.assertEqual(self.svc.roles.roles_for(self.user.id), ["user"])
        self.assertTrue(self.svc.roles.has_permission(self.user.id, "tokens:write"))
        self.assertFalse(self.svc.roles.has_permission(self.user.id, "users:read"))

    def test_grant_and_revoke(self):
        self.assertTrue(self.svc.roles.grant(self.user.id, "support"))
        self.assertFalse(self.svc.roles.grant(self.user.id, "support"))
        self.svc.roles.require(self.user.id, "sessions:revoke")
        self.assertTrue(self.svc.roles.revoke(self.user.id, "support"))
        with self.assertRaises(PermissionDenied):
            self.svc.roles.require(self.user.id, "sessions:revoke")

    def test_unknown_role(self):
        with self.assertRaises(ValidationError):
            self.svc.roles.grant(self.user.id, "superuser")

    def test_role_permissions_are_known(self):
        for role, perms in ROLE_PERMISSIONS.items():
            self.assertLessEqual(perms, ALL_PERMISSIONS, role)


if __name__ == "__main__":
    unittest.main()
