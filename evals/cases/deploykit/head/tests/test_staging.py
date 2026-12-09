import os

from deploykit import staging

from .support import TargetFixture


class StagingTests(TargetFixture):
    def test_staged_removes_on_success_and_error(self):
        layout = self.make_target().layout
        with staging.staged(layout) as path:
            self.assertTrue(os.path.isdir(path))
            open(os.path.join(path, "f"), "w").close()
        self.assertFalse(os.path.exists(path))
        with self.assertRaises(RuntimeError):
            with staging.staged(layout) as path:
                raise RuntimeError("boom")
        self.assertFalse(os.path.exists(path))
        self.assertEqual(staging.leftovers(layout), [])

    def test_staged_tolerates_moved_directory(self):
        layout = self.make_target().layout
        with staging.staged(layout) as path:
            os.rename(path, os.path.join(self.tmp, "moved"))
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "moved")))

    def test_leftovers(self):
        layout = self.make_target().layout
        self.assertEqual(staging.leftovers(layout), [])
        path = staging.create(layout)
        self.assertEqual(staging.leftovers(layout), [path])
        staging.discard(path)
        self.assertEqual(staging.leftovers(layout), [])
