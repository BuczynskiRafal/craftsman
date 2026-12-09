import json
import os
import types

from deploykit import manifest
from deploykit.context import DeployOptions, context_for
from deploykit.logs import MemoryLog
from deploykit.timing import Stopwatch

from .support import TargetFixture


class ManifestTests(TargetFixture):
    def plan(self, **kw):
        data = dict(release="20260101000000", source="source", digest="d" * 64, files=3, size=99)
        data.update(kw)
        return types.SimpleNamespace(**data)

    def test_build(self):
        ctx = context_for(
            self.make_target(),
            clock=self.clock,
            log=MemoryLog(self.clock),
            user="ci",
            options=DeployOptions(ref="main", message="Fix totals"),
        )
        watch = Stopwatch(self.clock)
        self.clock.advance(2)
        watch.lap("build")
        data = manifest.build(self.plan(), ctx, watch)
        self.assertEqual(data["id"], "20260101000000")
        self.assertEqual(data["target"], "web")
        self.assertEqual(data["ref"], "main")
        self.assertEqual(data["message"], "Fix totals")
        self.assertEqual(data["created_at"], "2026-01-01T00:00:02Z")
        self.assertIsNone(data["activated_at"])
        self.assertEqual(data["timings_ms"], {"build": 2000.0})
        json.dumps(data)

    def test_write_read_and_mark_activated(self):
        path = os.path.join(self.tmp, "rel")
        os.makedirs(path)
        manifest.write(path, {"id": "x", "activated_at": None})
        self.assertEqual(manifest.read(path)["id"], "x")
        data = manifest.mark_activated(path, 1_767_225_600)
        self.assertEqual(data["activated_at"], "2026-01-01T00:00:00Z")
        self.assertEqual(manifest.read(path)["activated_at"], "2026-01-01T00:00:00Z")
        self.assertEqual(manifest.read(path)["id"], "x")

    def test_read_missing(self):
        with self.assertRaises(FileNotFoundError):
            manifest.read(self.tmp)

    def test_summary(self):
        self.assertEqual(
            manifest.summary({"ref": "v1.2", "source": "archive:app.tgz", "message": "hotfix"}),
            "v1.2 app.tgz 'hotfix'",
        )
        self.assertEqual(manifest.summary({"ref": None, "source": "source", "message": None}), "")
