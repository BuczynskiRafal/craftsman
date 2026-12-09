import os

from deploykit import status
from deploykit.deploy import Deployer
from deploykit.locking import DeployLock

from .support import TargetFixture


class StatusTests(TargetFixture):
    def test_nothing_deployed(self):
        target = self.make_target()
        st = status.target_status(target, self.clock)
        self.assertIsNone(st["current"])
        self.assertIn("nothing deployed", status.format_status(st))

    def test_after_deploy(self):
        target = self.make_target(shared=["uploads"])
        result = Deployer(target, clock=self.clock, user="ci").deploy()
        st = status.target_status(target, self.clock)
        self.assertEqual(st["current"], result.release)
        self.assertEqual(st["broken_links"], [])
        text = status.format_status(st)
        self.assertIn(f"current  {result.release}", text)
        self.assertIn("by ci", text)
        self.assertIn("1 release on disk", text)
        self.assertIn("last     " + result.release, text)

    def test_lock_and_leftovers_are_shown(self):
        target = self.make_target()
        layout = target.layout.ensure()
        os.makedirs(os.path.join(layout.staging_dir, "stage-abc"))
        with DeployLock(layout.lock_path, self.clock, owner="someone"):
            text = status.format_status(status.target_status(target, self.clock))
        self.assertIn("locked   by someone", text)
        self.assertIn("1 leftover directory", text)
