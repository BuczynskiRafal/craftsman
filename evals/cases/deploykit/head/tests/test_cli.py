import io
import os
import zipfile

from deploykit import activation, releases, staging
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

    def test_deploy_records_ref_and_message(self):
        code, out, err = self.run_cli("deploy", "--ref", "v2.0", "--message", "Spring release")
        self.assertEqual(code, 0, err)
        code, out, _ = self.run_cli("releases")
        self.assertIn("v2.0 'Spring release'", out)
        code, out, _ = self.run_cli("status")
        self.assertIn("from     v2.0", out)
        self.assertIn("live     first activated", out)

    def test_deploy_archive(self):
        archive = os.path.join(self.tmp, "site.zip")
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("index.html", "<h1>hi</h1>")
        code, out, err = self.run_cli("deploy", "--artifact", archive)
        self.assertEqual(code, 0, err)
        self.assertIn("(1 file)", out)
        layout = self.make_target().layout
        self.assertEqual(self.read(layout.current_link, "index.html"), "<h1>hi</h1>")
        code, out, _ = self.run_cli("status")
        self.assertIn("from     site.zip", out)

    def test_unsupported_artifact(self):
        code, _, err = self.run_cli("deploy", "--artifact", os.path.join(self.tmp, "site.rar"))
        self.assertEqual(code, 1)
        self.assertIn("unsupported artifact", err)

    def test_dry_run(self):
        self.run_cli("deploy")
        layout = self.make_target().layout
        before = releases.list_releases(layout)
        code, out, err = self.run_cli("deploy", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("previous  " + before[0], out)
        self.assertIn("prune     nothing", out)
        releases.invalidate(layout)
        self.assertEqual(releases.list_releases(layout), before)
        self.assertEqual(staging.leftovers(layout), [])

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
