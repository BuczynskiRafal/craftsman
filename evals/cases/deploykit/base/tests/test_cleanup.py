import os

from deploykit import activation, cleanup, releases
from deploykit.logs import MemoryLog

from .support import TargetFixture

IDS = ["20260101000000", "20260102000000", "20260103000000", "20260104000000"]


class PruneTests(TargetFixture):
    def setUp(self):
        super().setUp()
        self.layout = self.make_target().layout.ensure()
        for rid in IDS:
            self.make_release(self.layout, rid)
        activation.activate(self.layout, IDS[-1])

    def test_keeps_newest(self):
        log = MemoryLog(self.clock)
        self.assertEqual(cleanup.prune(self.layout, 2, log), IDS[:2])
        self.assertEqual(releases.list_releases(self.layout), IDS[2:])
        self.assertEqual([r["release"] for r in log.records], IDS[:2])

    def test_nothing_to_prune(self):
        self.assertEqual(cleanup.prune(self.layout, 10), [])
        self.assertEqual(releases.list_releases(self.layout), IDS)

    def test_never_removes_live_release(self):
        activation.activate(self.layout, IDS[0])
        self.assertEqual(cleanup.prune(self.layout, 1), IDS[1:3])
        self.assertEqual(releases.list_releases(self.layout), [IDS[0], IDS[3]])

    def test_keep_must_be_positive(self):
        with self.assertRaises(ValueError):
            cleanup.prune(self.layout, 0)


class IncompleteTests(TargetFixture):
    def test_removes_releases_without_info(self):
        layout = self.make_target().layout.ensure()
        self.make_release(layout, "20260101000000")
        self.make_release(layout, "20260102000000", complete=False)
        self.make_release(layout, "20260103000000")
        activation.activate(layout, "20260103000000")
        self.assertEqual(cleanup.incomplete_releases(layout), ["20260102000000"])
        self.assertEqual(cleanup.remove_incomplete(layout), ["20260102000000"])
        self.assertEqual(releases.list_releases(layout), ["20260101000000", "20260103000000"])

    def test_live_release_is_kept_even_without_info(self):
        layout = self.make_target().layout.ensure()
        path = self.make_release(layout, "20260101000000")
        os.unlink(os.path.join(path, releases.INFO_FILE))
        activation.activate(layout, "20260101000000")
        self.assertEqual(cleanup.remove_incomplete(layout), [])
