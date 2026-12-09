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

        hooks.register("pre_build", veto)
        with self.assertRaises(HookError):
            self.deploy(target, hooks=hooks)
        self.assertEqual(releases.list_releases(target.layout), [])
        self.assertIsNone(releases.current_release(target.layout))

    def test_hook_order_and_payload(self):
        target = self.make_target()
        hooks = HookRegistry()
        calls = []
        for event in ("pre_build", "post_build", "pre_activate", "post_activate"):
            hooks.register(event, lambda _e=event, **kw: calls.append((_e, kw["release"], kw.get("previous"))))
        first = self.deploy(target, hooks=hooks)
        calls.clear()
        second = self.deploy(target, hooks=hooks)
        self.assertEqual([c[0] for c in calls], ["pre_build", "post_build", "pre_activate", "post_activate"])
        self.assertEqual(calls[-1], ("post_activate", second.release, first.release))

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


class CommandHookDeployTests(TargetFixture):
    def deploy(self, target, options=None, log=None):
        result = Deployer(target, clock=self.clock, log=log, user="ci", options=options).deploy()
        self.clock.advance(60)
        return result

    def hook(self, code):
        return f"{PYTHON} -c \"{code}\""

    def test_pre_deploy_runs_in_new_release_before_activation(self):
        code = "import os; open('seen.txt', 'w').write('{release} ' + os.path.basename(os.path.realpath('../../current')))"
        target = self.make_target(hooks={"pre_deploy": [self.hook(code)]})
        first = self.deploy(target)
        second = self.deploy(target)
        text = self.read(target.layout.release_path(second.release), "seen.txt")
        self.assertEqual(text, f"{second.release} {first.release}")

    def test_failing_pre_deploy_keeps_live_release(self):
        target = self.make_target()
        first = self.deploy(target)
        broken = self.make_target(hooks={"pre_deploy": [self.hook("import sys; sys.exit(1)")]})
        log = MemoryLog(self.clock)
        with self.assertRaises(HookError):
            self.deploy(broken, log=log)
        self.assertEqual(releases.current_release(target.layout), first.release)
        self.assertEqual(releases.list_releases(target.layout), [first.release])
        self.assertEqual(log.records[-1]["event"], "deploy_failed")
        self.assertEqual(staging.leftovers(target.layout), [])

    def test_failing_post_deploy_is_reported(self):
        target = self.make_target(
            hooks={"post_deploy": [self.hook("import sys; sys.exit(1)"), self.hook("open('after.txt', 'w')")]}
        )
        log = MemoryLog(self.clock)
        result = self.deploy(target, log=log)
        self.assertEqual(releases.current_release(target.layout), result.release)
        self.assertEqual(len(result.hook_failures), 1)
        self.assertTrue(os.path.exists(os.path.join(target.layout.current_link, "after.txt")))
        self.assertEqual(log.records[-1]["event"], "deploy")

    def test_ref_and_message_reach_hooks_and_manifest(self):
        from deploykit.context import DeployOptions

        code = "open('note.txt', 'w').write('{ref},{message},{target},{user}')"
        target = self.make_target(hooks={"post_deploy": [self.hook(code)]})
        result = self.deploy(target, options=DeployOptions(ref="main", message="Fix totals"))
        self.assertEqual(self.read(target.layout.current_link, "note.txt"), "main,Fix totals,web,ci")
        info = releases.release_info(target.layout, result.release)
        self.assertEqual((info["ref"], info["message"]), ("main", "Fix totals"))
        self.assertIsNotNone(info["activated_at"])
        self.assertEqual(info["source"], "source")


class ArchiveDeployTests(TargetFixture):
    def make_archive(self, name="app-1.2.tar.gz"):
        import io
        import tarfile

        path = os.path.join(self.tmp, name)
        with tarfile.open(path, "w:gz") as tf:
            for rel, data in (("app-1.2/app.py", b"print('v1.2')\n"), ("app-1.2/uploads/x.txt", b"x")):
                info = tarfile.TarInfo(rel)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        return path

    def test_archive_is_unpacked_into_the_release(self):
        from deploykit.context import DeployOptions

        target = self.make_target(strip_components=1, shared=["uploads"], build=FAIL_COMMAND)
        archive = self.make_archive()
        result = Deployer(target, clock=self.clock, user="ci", options=DeployOptions(artifact=archive)).deploy()
        layout = target.layout
        self.assertEqual(self.read(layout.current_link, "app.py"), "print('v1.2')\n")
        self.assertTrue(os.path.islink(os.path.join(layout.current_link, "uploads")))
        info = releases.release_info(layout, result.release)
        self.assertEqual(info["source"], "archive:app-1.2.tar.gz")
        self.assertEqual(info["files"], 2)
        self.assertEqual(staging.leftovers(layout), [])

    def test_broken_archive_leaves_no_release(self):
        from deploykit.context import DeployOptions
        from deploykit.errors import ArtifactError

        target = self.make_target()
        bad = os.path.join(self.tmp, "bad.tar.gz")
        with open(bad, "wb") as fh:
            fh.write(b"garbage")
        with self.assertRaises(ArtifactError):
            Deployer(target, clock=self.clock, user="ci", options=DeployOptions(artifact=bad)).deploy()
        self.assertEqual(os.listdir(target.layout.releases_dir), [])


class PlanTests(TargetFixture):
    def test_plan_changes_nothing_live(self):
        first = Deployer(self.make_target(), clock=self.clock, user="ci").deploy()
        target = self.make_target(keep_releases=1, hooks={"pre_deploy": ["bin/migrate {release}"]})
        self.clock.advance(60)
        deployer = Deployer(target, clock=self.clock, user="ci")
        plan = deployer.plan()
        deployer.discard(plan)
        self.assertEqual(plan.previous, first.release)
        self.assertEqual(plan.prune, [first.release])
        self.assertEqual(plan.hooks["pre_deploy"], [f"bin/migrate {plan.release}"])
        self.assertEqual(releases.current_release(target.layout), first.release)
        self.assertEqual(staging.leftovers(target.layout), [])
        text = plan.describe()
        self.assertIn(f"release   {plan.release}", text)
        self.assertIn("4 files", text)
        self.assertIn(f"prune     {first.release}", text)

    def test_execute_on_a_locked_target_discards_the_stage(self):
        target = self.make_target()
        deployer = Deployer(target, clock=self.clock, user="ci")
        plan = deployer.plan()
        with DeployLock(target.layout.lock_path, self.clock, owner="other"):
            with self.assertRaises(LockError):
                deployer.execute(plan)
        self.assertEqual(staging.leftovers(target.layout), [])

    def test_plan_then_execute(self):
        target = self.make_target()
        deployer = Deployer(target, clock=self.clock, user="ci")
        plan = deployer.plan()
        result = deployer.execute(plan)
        self.assertEqual(result.release, plan.release)
        self.assertEqual(releases.current_release(target.layout), plan.release)
        self.assertEqual(staging.leftovers(target.layout), [])
