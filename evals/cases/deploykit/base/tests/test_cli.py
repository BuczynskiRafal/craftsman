import io
import os

from deploykit import activation, releases
from deploykit.cli import main

from .support import TargetFixture


class CliTests(TargetFixture):
    def setUp(self):
        super().setUp()
        self.config = self.write_config({"web": {"root": "target", "source": "src", "keep_releases": 2}})

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(["--config", self.config, *argv], out=out, err=err, clock=self.clock)
        self.clock.advance(60)
        return code, out.getvalue(), err.getvalue()

    def test_deploy_and_status(self):
        code, out, err = self.run_cli("deploy")
        self.assertEqual(code, 0, err)
        self.assertIn("deployed web release", out)
        code, out, _ = self.run_cli("status")
        self.assertIn("1 release on disk", out)
        code, out, _ = self.run_cli("targets")
        self.assertTrue(out.startswith("web\t"))

    def test_releases_newest_first(self):
        self.run_cli("deploy")
        self.run_cli("deploy")
        code, out, _ = self.run_cli("releases")
        lines = out.splitlines()[1:]
        self.assertTrue(lines[0].startswith("*"))
        self.assertGreater(lines[0].split()[1], lines[1].split()[0])

    def test_rollback(self):
        self.run_cli("deploy")
        self.run_cli("deploy")
        layout = self.make_target().layout
        ids = releases.list_releases(layout)
        code, out, err = self.run_cli("rollback")
        self.assertEqual(code, 0, err)
        self.assertIn(f"to {ids[0]}", out)
        code, out, err = self.run_cli("rollback")
        self.assertEqual(code, 1)
        self.assertIn("deploykit:", err)

    def test_prune_removes_incomplete_and_old(self):
        layout = self.make_target().layout.ensure()
        for rid in ("20260101000000", "20260102000000", "20260103000000"):
            self.make_release(layout, rid)
        self.make_release(layout, "20260102120000", complete=False)
        activation.activate(layout, "20260103000000")
        code, out, err = self.run_cli("prune")
        self.assertEqual(code, 0, err)
        self.assertIn("removed incomplete 20260102120000", out)
        self.assertIn("pruned 20260101000000", out)
        self.assertEqual(sorted(os.listdir(layout.releases_dir)), ["20260102000000", "20260103000000"])
        code, out, _ = self.run_cli("prune", "--keep", "5")
        self.assertIn("nothing to prune", out)

    def test_history_and_log(self):
        self.run_cli("deploy")
        code, out, _ = self.run_cli("history")
        self.assertIn("1 deploys, 0 failed", out)
        code, out, _ = self.run_cli("log", "--tail", "1")
        self.assertIn(" deploy ", out)

    def test_retire(self):
        self.run_cli("deploy")
        code, out, _ = self.run_cli("retire")
        self.assertIn("retired web", out)
        code, out, _ = self.run_cli("retire")
        self.assertIn("is not live", out)
        self.assertEqual(len(releases.list_releases(self.make_target().layout)), 1)

    def test_show(self):
        code, out, _ = self.run_cli("show", "web")
        self.assertIn("keep:     2", out)

    def test_config_error(self):
        out, err = io.StringIO(), io.StringIO()
        code = main(["--config", os.path.join(self.tmp, "none.json"), "targets"], out=out, err=err)
        self.assertEqual(code, 1)
        self.assertIn("not found", err.getvalue())
