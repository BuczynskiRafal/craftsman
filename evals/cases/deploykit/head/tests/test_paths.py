import os
import tempfile
import unittest

from deploykit import paths
from deploykit.errors import ReleaseError


class SafeJoinTests(unittest.TestCase):
    def test_joins_inside(self):
        self.assertEqual(paths.safe_join("/srv/app", "a", "b.txt"), "/srv/app/a/b.txt")
        self.assertEqual(paths.safe_join("/srv/app", "a/../b"), "/srv/app/b")
        self.assertEqual(paths.safe_join("/srv/app", ""), "/srv/app")

    def test_rejects_climbing_out(self):
        for bad in ("../etc", "a/../../etc", "a/b/../../../x"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                paths.safe_join("/srv/app", bad)

    def test_rejects_absolute(self):
        with self.assertRaises(ValueError):
            paths.safe_join("/srv/app", "/etc/passwd")

    def test_sibling_with_common_prefix_is_outside(self):
        with self.assertRaises(ValueError):
            paths.safe_join("/srv/app", "../app2/x")


class LayoutTests(unittest.TestCase):
    def test_paths(self):
        layout = paths.Layout("/srv/web")
        self.assertEqual(layout.releases_dir, "/srv/web/releases")
        self.assertEqual(layout.current_link, "/srv/web/current")
        self.assertEqual(layout.log_file, "/srv/web/logs/deploy.log")
        self.assertEqual(layout.staging_dir, "/srv/web/.staging")
        self.assertEqual(layout.release_path("20260101000000"), "/srv/web/releases/20260101000000")

    def test_release_path_validates_ids(self):
        layout = paths.Layout("/srv/web")
        for bad in ("../x", "2026", "20260101000000/..", ""):
            with self.subTest(bad=bad), self.assertRaises(ReleaseError):
                layout.release_path(bad)

    def test_shared_path(self):
        layout = paths.Layout("/srv/web")
        self.assertEqual(layout.shared_path("uploads"), "/srv/web/shared/uploads")
        with self.assertRaises(ReleaseError):
            layout.shared_path("../current")

    def test_ensure_creates_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            layout = paths.Layout(os.path.join(tmp, "t")).ensure()
            for d in (layout.releases_dir, layout.shared_dir, layout.logs_dir, layout.staging_dir):
                self.assertTrue(os.path.isdir(d))

    def test_equality(self):
        self.assertEqual(paths.Layout("/a/b"), paths.Layout("/a/b/"))
        self.assertEqual(len({paths.Layout("/a"), paths.Layout("/a")}), 1)


if __name__ == "__main__":
    unittest.main()
