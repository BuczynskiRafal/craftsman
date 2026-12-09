import os

from deploykit import releases, staging
from deploykit.deploy import Deployer, deploy
from deploykit.errors import CommandError, HealthCheckError, HookError, LockError, ReleaseError
from deploykit.hooks import HookRegistry
from deploykit.locking import DeployLock
from deploykit.logs import MemoryLog

from .support import FAIL_COMMAND, OK_COMMAND, PYTHON, TargetFixture


class DeployTests(TargetFixture):
    def deploy(self, target, hooks=None, log=None):
        result = Deployer(target, clock=self.clock, hooks=hooks, log=log, user="ci").deploy()
        self.clock.advance(60)
        return result

    def test_first_deploy(self):
        target = self.make_target(shared=["uploads"])
        log = MemoryLog(self.clock)
        result = self.deploy(target, log=log)
        layout = target.layout
        self.assertIsNone(result.previous)
        self.assertEqual(releases.current_release(layout), result.release)
        self.assertEqual(self.read(layout.current_link, "app.py"), "print('hello')\n")
        self.assertTrue(os.path.islink(os.path.join(layout.current_link, "uploads")))
        info = releases.release_info(layout, result.release)
        self.assertEqual(info["files"], 4)
        self.assertEqual(info["user"], "ci")
        self.assertEqual([r["event"] for r in log.records], ["deploy_started", "deploy"])
        self.assertEqual(staging.leftovers(layout), [])
        self.assertFalse(os.path.exists(layout.lock_path))

    def test_second_deploy_records_previous_and_prunes(self):
        target = self.make_target(keep_releases=2)
        first = self.deploy(target)
        second = self.deploy(target)
        third = self.deploy(target)
        self.assertEqual(second.previous, first.release)
        self.assertEqual(third.pruned, [first.release])
        self.assertEqual(releases.list_releases(target.layout), [second.release, third.release])

    def test_failed_build_leaves_live_release(self):
        target = self.make_target()
        first = self.deploy(target)
        broken = self.make_target(build=FAIL_COMMAND)
        log = MemoryLog(self.clock)
        with self.assertRaises(CommandError):
            self.deploy(broken, log=log)
        self.assertEqual(releases.current_release(target.layout), first.release)
        self.assertEqual(releases.list_releases(target.layout), [first.release])
        self.assertEqual(log.records[-1]["event"], "deploy_failed")
        self.assertEqual(staging.leftovers(target.layout), [])

    def test_health_failure_rolls_back(self):
        good = self.make_target(healthcheck=OK_COMMAND)
        first = self.deploy(good)
        bad = self.make_target(healthcheck={"command": FAIL_COMMAND, "retries": 0})
        hooks = HookRegistry()
        seen = []
        hooks.register("after_rollback", lambda **kw: seen.append((kw["release"], kw["previous"])))
        with self.assertRaises(HealthCheckError) as ctx:
            Deployer(bad, clock=self.clock, hooks=hooks, user="ci").deploy()
        self.assertIn("rolled back to " + first.release, str(ctx.exception))
        self.assertEqual(releases.current_release(good.layout), first.release)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], first.release)

    def test_health_failure_on_first_deploy(self):
        bad = self.make_target(healthcheck={"command": FAIL_COMMAND, "retries": 0})
        with self.assertRaises(HealthCheckError):
            self.deploy(bad)

    def test_plugin_veto_stops_before_anything_changes(self):
        target = self.make_target()
        hooks = HookRegistry()

        def veto(**_):
            raise RuntimeError("no")

        hooks.register("before_build", veto)
        with self.assertRaises(HookError):
            self.deploy(target, hooks=hooks)
        self.assertEqual(releases.list_releases(target.layout), [])
        self.assertIsNone(releases.current_release(target.layout))

    def test_hook_order_and_payload(self):
        target = self.make_target()
        hooks = HookRegistry()
        calls = []
        for event in ("before_build", "after_build", "before_activate", "after_activate"):
            hooks.register(event, lambda _e=event, **kw: calls.append((_e, kw["release"], kw.get("previous"))))
        first = self.deploy(target, hooks=hooks)
        calls.clear()
        second = self.deploy(target, hooks=hooks)
        self.assertEqual([c[0] for c in calls], ["before_build", "after_build", "before_activate", "after_activate"])
        self.assertEqual(calls[-1], ("after_activate", second.release, first.release))

    def test_locked_target(self):
        target = self.make_target()
        target.layout.ensure()
        with DeployLock(target.layout.lock_path, self.clock, owner="other"):
            with self.assertRaises(LockError):
                self.deploy(target)

    def test_same_second_is_refused(self):
        target = self.make_target()
        deploy(target, clock=self.clock)
        with self.assertRaises(ReleaseError):
            deploy(target, clock=self.clock)

    def test_duration_is_logged_in_seconds(self):
        script = "import time"
        target = self.make_target(build=[PYTHON, "-c", script])
        log = MemoryLog(self.clock)
        self.deploy(target, log=log)
        record = log.last("deploy")
        self.assertIsInstance(record["duration"], float)
        self.assertGreaterEqual(record["duration"], 0.0)
