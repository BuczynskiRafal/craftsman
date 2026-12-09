import os

from deploykit import shared

from .support import TargetFixture


class SharedTests(TargetFixture):
    def test_first_release_seeds_shared(self):
        target = self.make_target(shared=["uploads", "config/local.env"])
        layout = target.layout.ensure()
        path = self.make_release(layout, "20260101000000", files={"uploads/a.txt": "a", "app.py": ""})
        linked = shared.link_shared(target, layout, path)
        self.assertEqual(linked, ["uploads", "config/local.env"])
        self.assertTrue(os.path.islink(os.path.join(path, "uploads")))
        self.assertEqual(self.read(layout.shared_dir, "uploads", "a.txt"), "a")
        self.assertEqual(self.read(path, "uploads", "a.txt"), "a")
        self.assertTrue(os.path.isdir(os.path.join(layout.shared_dir, "config", "local.env")))
        self.assertEqual(shared.check_links(target, layout, path), [])

    def test_later_release_replaces_its_copy(self):
        target = self.make_target(shared=["uploads"])
        layout = target.layout.ensure()
        first = self.make_release(layout, "20260101000000", files={"uploads/a.txt": "old"})
        shared.link_shared(target, layout, first)
        second = self.make_release(layout, "20260102000000", files={"uploads/a.txt": "new"})
        shared.link_shared(target, layout, second)
        self.assertEqual(self.read(second, "uploads", "a.txt"), "old")

    def test_check_links_reports_missing(self):
        target = self.make_target(shared=["uploads"])
        layout = target.layout.ensure()
        path = self.make_release(layout, "20260101000000")
        self.assertEqual(shared.check_links(target, layout, path), ["uploads"])
