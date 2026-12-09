from jobrunner.clock import FakeClock
from jobrunner.config import Config
from jobrunner.errors import HookError, LockedError
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.lock import RunLock
from jobrunner.runner import Runner
from jobrunner.state import StateFile
from jobrunner.status import Status
from jobrunner.store import ResultStore
from tests.helpers import Calls, TempDirCase, job


class RunnerTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.calls = Calls()
        self.clock = FakeClock()
        self.config = Config(
            jobfile=self.tmp / "jobs.json",
            state_path=self.tmp / "state.json",
            store_dir=self.tmp / "runs",
            lock_path=self.tmp / "run.lock",
        )
        self.fail_build = False

    def build(self, ctx):
        self.calls.log.append((ctx.name, ctx.attempt))
        if self.fail_build:
            raise RuntimeError("compile error")
        return "artifact"

    def graph(self) -> Graph:
        return Graph(
            [
                job("fetch", self.calls.ok("data")),
                job("build", self.build, ["fetch"]),
                job("test", self.calls.ok(), ["build"], tags={"ci"}),
                job("docs", self.calls.ok(), ["fetch"], tags={"docs"}),
            ]
        )

    def runner(self, hooks: HookManager | None = None) -> Runner:
        return Runner(self.graph(), self.config, clock=self.clock, hooks=hooks)

    def test_run_saves_state_and_record(self) -> None:
        outcome = self.runner().run()
        self.assertTrue(outcome.summary.ok)
        self.assertEqual(self.calls.names(), ["fetch", "build", "test", "docs"])
        state = StateFile.load(self.config.state_path)
        self.assertEqual(state.succeeded(), {"fetch", "build", "test", "docs"})
        self.assertEqual(state.last_run, outcome.run_id)
        record = ResultStore(self.config.store_dir).load_run(outcome.run_id)
        self.assertEqual(record.summary["succeeded"], 4)
        self.assertEqual(record.metrics["counters"]["jobs.succeeded"], 4)
        self.assertFalse(self.config.lock_path.exists())

    def test_resume_leaves_out_succeeded_jobs(self) -> None:
        self.fail_build = True
        first = self.runner().run()
        self.assertFalse(first.summary.ok)
        self.fail_build = False
        self.calls.log.clear()
        second = self.runner().run(resume=True)
        self.assertTrue(second.summary.ok)
        self.assertEqual(second.resumed, ["fetch", "docs"])
        self.assertEqual(self.calls.names(), ["build", "test"])

    def test_tags_with_and_without_deps(self) -> None:
        self.runner().run(tags=["ci"])
        self.assertEqual(self.calls.names(), ["fetch", "build", "test"])
        self.calls.log.clear()
        outcome = self.runner().run(["test"], with_deps=False)
        self.assertEqual(self.calls.names(), ["test"])
        self.assertTrue(outcome.summary.ok)

    def test_only_without_state_skips(self) -> None:
        outcome = self.runner().run(["test"], with_deps=False)
        self.assertIs(outcome.results[0].status, Status.SKIPPED)

    def test_error_counts_in_the_record(self) -> None:
        self.fail_build = True
        outcome = self.runner().run()
        self.assertEqual(outcome.metrics["counters"]["errors.RuntimeError"], 1)
        hooks = HookManager()
        self.runner(hooks).run()
        self.assertEqual(hooks.handlers("job_failure"), [])

    def test_locked(self) -> None:
        with RunLock(self.config.lock_path, self.clock):
            with self.assertRaises(LockedError):
                self.runner().run()

    def test_strict_hook_still_saves_state(self) -> None:
        hooks = HookManager(strict=True)
        hooks.register("run_end", lambda event, **p: 1 / 0)
        with self.assertRaises(HookError):
            self.runner(hooks).run()
        self.assertEqual(StateFile.load(self.config.state_path).succeeded(), {"fetch", "build", "test", "docs"})
        self.assertFalse(self.config.lock_path.exists())

    def test_keep_runs(self) -> None:
        self.config = Config(**{**self.config.__dict__, "keep_runs": 1})
        for _ in range(3):
            self.runner().run()
            self.clock.advance(5)
        self.assertEqual(len(ResultStore(self.config.store_dir).run_ids()), 1)

    def test_plan(self) -> None:
        waves = self.runner().plan()
        self.assertEqual([w.jobs for w in waves], [("fetch",), ("build", "docs"), ("test",)])
        self.runner().run(["build"])
        waves = self.runner().plan(["test"], with_deps=False)
        self.assertEqual([w.jobs for w in waves], [("test",)])
