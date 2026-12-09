import os

from deploykit import activation, fsutil, manifest, releases
from deploykit.errors import ReleaseError

from .support import TargetFixture


class ReleaseTests(TargetFixture):
    def setUp(self):
        super().setUp()
        self.layout = self.make_target().layout.ensure()

    def test_list_is_sorted_and_ignores_junk(self):
        for rid in ("20260103000000", "20260101000000", "20260102000000"):
            self.make_release(self.layout, rid)
        os.makedirs(os.path.join(self.layout.releases_dir, "notes"))
        open(os.path.join(self.layout.releases_dir, "20260104000000"), "w").close()
        releases.invalidate(self.layout)
        self.assertEqual(
            releases.list_releases(self.layout), ["20260101000000", "20260102000000", "20260103000000"]
        )

    def test_list_is_memoized_until_invalidated(self):
        self.make_release(self.layout, "20260101000000")
        self.assertEqual(releases.list_releases(self.layout), ["20260101000000"])
        os.makedirs(self.layout.release_path("20260102000000"))
        self.assertEqual(releases.list_releases(self.layout), ["20260101000000"])
        releases.invalidate(self.layout)
        self.assertEqual(len(releases.list_releases(self.layout)), 2)

    def test_create_release_moves_stage(self):
        releases.list_releases(self.layout)
        stage = os.path.join(self.layout.staging_dir, "stage-x")
        os.makedirs(stage)
        open(os.path.join(stage, "app.py"), "w").close()
        path = releases.create_release(self.layout, "20260101000000", stage)
        self.assertFalse(os.path.exists(stage))
        self.assertTrue(os.path.isfile(os.path.join(path, "app.py")))
        self.assertEqual(releases.list_releases(self.layout), ["20260101000000"])

    def test_release_info_reads_the_manifest(self):
        path = self.make_release(self.layout, "20260101000000", complete=False)
        manifest.write(path, {"id": "20260101000000", "ref": "main", "user": "ci", "files": 1})
        info = releases.release_info(self.layout, "20260101000000")
        self.assertEqual(info["ref"], "main")
        self.assertEqual(info["files"], 1)

    def test_release_info_of_a_release_without_manifest(self):
        path = self.make_release(self.layout, "20260101000000", complete=False)
        fsutil.atomic_write_json(
            os.path.join(path, releases.LEGACY_INFO_FILE),
            {"id": "20260101000000", "target": "web", "created_at": "2026-01-01T00:00:00Z", "user": "ci"},
        )
        info = releases.release_info(self.layout, "20260101000000")
        self.assertEqual(info["id"], "20260101000000")
        self.assertEqual(info["user"], "ci")
        self.assertIsNone(info["ref"])
        self.assertEqual(info["source"], "source")
        self.assertEqual(info["format"], 0)

    def test_create_release_refuses_existing(self):
        self.make_release(self.layout, "20260101000000")
        stage = os.path.join(self.layout.staging_dir, "stage-y")
        os.makedirs(stage)
        with self.assertRaises(ReleaseError):
            releases.create_release(self.layout, "20260101000000", stage)

    def test_current_release(self):
        self.assertIsNone(releases.current_release(self.layout))
        self.make_release(self.layout, "20260101000000")
        activation.activate(self.layout, "20260101000000")
        self.assertEqual(releases.current_release(self.layout), "20260101000000")

    def test_remove_release(self):
        self.make_release(self.layout, "20260101000000")
        self.make_release(self.layout, "20260102000000")
        activation.activate(self.layout, "20260102000000")
        self.assertEqual(len(releases.list_releases(self.layout)), 2)
        releases.remove_release(self.layout, "20260101000000")
        self.assertEqual(releases.list_releases(self.layout), ["20260102000000"])
        with self.assertRaises(ReleaseError):
            releases.remove_release(self.layout, "20260102000000")

    def test_release_info_of_incomplete_release(self):
        self.make_release(self.layout, "20260101000000", complete=False)
        self.assertIsNone(releases.release_info(self.layout, "20260101000000"))

    def test_describe(self):
        self.make_release(self.layout, "20260101000000")
        self.make_release(self.layout, "20260102000000", complete=False)
        activation.activate(self.layout, "20260101000000")
        rows = releases.describe(self.layout)
        self.assertEqual([(r, live) for r, live, _ in rows], [("20260101000000", True), ("20260102000000", False)])
        self.assertIsNone(rows[1][2])
