import threading

from jobrunner.clock import FakeClock
from jobrunner.errors import HookError
from jobrunner.executor import Executor
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.metrics import Metrics
from jobrunner.state import StateFile
from jobrunner.status import Status
from tests.helpers import Calls, TempDirCase, chain, diamond, job, retrying


class ExecutorTests(TempDirCase):
    workers = 1

    def setUp(self) -> None:
        super().setUp()
        self.calls = Calls()
        self.clock = FakeClock()
        self.hooks = HookManager()
        self.metrics = Metrics()
        self.state = StateFile(self.tmp / "state.json")

    def executor(self, graph: Graph, fail_fast: bool = False) -> Executor:
        return Executor(
            graph,
            hooks=self.hooks,
            metrics=self.metrics,
            state=self.state,
            clock=self.clock,
            workers=self.workers,
            fail_fast=fail_fast,
        )

    def test_runs_dependencies_first(self) -> None:
        results = self.executor(diamond(self.calls)).run("r1")
        names = self.calls.names()
        self.assertEqual(names[0], "fetch")
        self.assertEqual(names[-1], "merge")
        self.assertEqual(sorted(r.name for r in results), ["fetch", "left", "merge", "right"])
        self.assertTrue(all(r.ok for r in results))
        self.assertEqual(self.metrics.counter("jobs.succeeded"), 4)
        self.assertEqual(self.metrics.counter("jobs.started"), 4)

    def test_outputs_flow_downstream(self) -> None:
        seen = {}

        def merge(ctx):
            seen.update(ctx.upstream)
            return ctx.output_of("left") + ctx.output_of("right")

        graph = Graph([job("left", self.calls.ok(2)), job("right", self.calls.ok(3)), job("merge", merge, ["left", "right"])])
        results = self.executor(graph).run("r1")
        self.assertEqual(seen, {"left": 2, "right": 3})
        self.assertEqual(results[-1].output, 5)

    def test_failure_skips_dependents_but_not_others(self) -> None:
        graph = Graph(
            [
                job("a", self.calls.fail()),
                job("b", self.calls.ok(), ["a"]),
                job("c", self.calls.ok(), ["b"]),
                job("d", self.calls.ok()),
            ]
        )
        results = {r.name: r for r in self.executor(graph).run("r1")}
        self.assertIs(results["a"].status, Status.FAILED)
        self.assertEqual(results["a"].error, "RuntimeError: boom")
        self.assertIs(results["b"].status, Status.SKIPPED)
        self.assertIs(results["c"].status, Status.SKIPPED)
        self.assertIs(results["d"].status, Status.SUCCEEDED)
        self.assertEqual(sorted(self.calls.names()), ["a", "d"])
        self.assertEqual(self.metrics.counter("jobs.skipped"), 2)

    def test_fail_fast_cancels_what_has_not_started(self) -> None:
        def long(ctx):
            ctx.stop.wait(2.0)
            return "stopped" if ctx.should_stop() else "finished"

        graph = Graph(
            [
                job("long", long),
                job("bad", self.calls.fail()),
                job("later", self.calls.ok(), ["long"]),
            ]
        )
        self.workers = 2
        results = {r.name: r for r in self.executor(graph, fail_fast=True).run("r1")}
        self.assertIs(results["bad"].status, Status.FAILED)
        self.assertIs(results["long"].status, Status.SUCCEEDED)
        self.assertEqual(results["long"].output, "stopped")
        self.assertIs(results["later"].status, Status.CANCELLED)
        self.assertNotIn("later", self.calls.names())

    def test_retry_with_backoff(self) -> None:
        graph = Graph([job("flaky", self.calls.flaky(2), retry=retrying(3, delay=1.5))])
        retries = []
        self.hooks.register("job_retry", lambda event, **p: retries.append((p["attempt"], p["delay"])))
        [result] = self.executor(graph).run("r1")
        self.assertTrue(result.ok)
        self.assertEqual(result.attempts, 3)
        self.assertEqual(self.clock.sleeps, [1.5, 3.0])
        self.assertEqual(retries, [(1, 1.5), (2, 3.0)])
        self.assertEqual(self.metrics.counter("job.retries"), 2)
        self.assertEqual(self.metrics.timer("job.duration").count, 3)

    def test_retries_exhausted(self) -> None:
        graph = Graph([job("flaky", self.calls.flaky(5), retry=retrying(2))])
        [result] = self.executor(graph).run("r1")
        self.assertIs(result.status, Status.FAILED)
        self.assertEqual(result.attempts, 2)
        self.assertEqual(result.error, "TimeoutError: attempt 2")

    def test_satisfied_external_dependency(self) -> None:
        graph = diamond(self.calls).subgraph(["left", "right", "merge"])
        results = self.executor(graph).run("r1", satisfied={"fetch"})
        self.assertTrue(all(r.ok for r in results))
        unsatisfied = self.executor(diamond(self.calls).subgraph(["left"])).run("r2")
        self.assertIs(unsatisfied[0].status, Status.SKIPPED)
        self.assertEqual(unsatisfied[0].error, "dependency fetch did not succeed")

    def test_state_is_updated(self) -> None:
        self.executor(chain(self.calls, "a", "b")).run("r9")
        self.assertIs(self.state.status("b"), Status.SUCCEEDED)
        self.assertEqual(self.state.entry("a")["run_id"], "r9")

    def test_state_has_the_result_before_the_hooks(self) -> None:
        seen = []
        self.hooks.register("job_success", lambda event, **p: seen.append(self.state.status(p["job"].name)))
        self.executor(chain(self.calls, "a", "b")).run("r1")
        self.assertEqual(seen, [Status.SUCCEEDED, Status.SUCCEEDED])

    def test_durations_use_the_clock(self) -> None:
        graph = Graph([job("slow", self.calls.slow(4.0))])
        [result] = self.executor(graph).run("r1")
        self.assertEqual(result.duration, 4.0)
        self.assertEqual(self.metrics.timer("job.duration").total, 4.0)
        self.assertTrue(result.worker.startswith("jobrunner"))

    def test_hook_events_in_order(self) -> None:
        events = []
        self.hooks.register_all(lambda event, **p: events.append(event))
        graph = Graph([job("a", self.calls.fail()), job("b", self.calls.ok(), ["a"])])
        self.executor(graph).run("r1")
        self.assertEqual(events, ["run_start", "job_start", "job_failure", "job_skip", "run_end"])

    def test_strict_hook_aborts(self) -> None:
        self.hooks.strict = True
        self.hooks.register("run_start", lambda event, **p: 1 / 0)
        with self.assertRaises(HookError):
            self.executor(chain(self.calls, "a")).run("r1")
        self.assertEqual(self.calls.names(), [])

    def test_priority_decides_who_starts_first(self) -> None:
        self.workers = 1
        graph = Graph(
            [
                job("low", self.calls.ok()),
                job("high", self.calls.ok(), priority=9),
                job("mid", self.calls.ok(), priority=3),
                job("after", self.calls.ok(), ["low"], priority=10),
            ]
        )
        self.executor(graph).run("r1")
        self.assertEqual(self.calls.names()[:3], ["high", "mid", "low"])
        self.assertEqual(self.calls.names()[-1], "after")

    def test_fail_fast_does_not_retry(self) -> None:
        def long(ctx):
            ctx.stop.wait(2.0)
            raise TimeoutError("gave up")

        self.workers = 2
        graph = Graph([job("long", long, retry=retrying(5)), job("bad", self.calls.fail())])
        results = {r.name: r for r in self.executor(graph, fail_fast=True).run("r1")}
        self.assertIs(results["long"].status, Status.FAILED)
        self.assertEqual(results["long"].attempts, 1)
        self.assertEqual(self.clock.sleeps, [])

    def test_skip_hook_fires_on_the_scheduler_thread(self) -> None:
        threads = []
        self.hooks.register("job_skip", lambda event, **p: threads.append(threading.current_thread().name))
        graph = Graph([job("a", self.calls.fail()), job("b", self.calls.ok(), ["a"]), job("c", self.calls.ok(), ["b"])])
        self.executor(graph).run("r1")
        self.assertEqual(threads, [threading.current_thread().name] * 2)

    def test_context_knows_its_worker(self) -> None:
        workers = []

        def look(ctx):
            workers.append((ctx.worker, threading.current_thread().name))
            return None

        [result] = self.executor(Graph([job("a", look)])).run("r1")
        self.assertEqual(workers[0][0], workers[0][1])
        self.assertEqual(result.worker, workers[0][0])

    def test_skipped_and_cancelled_jobs_are_in_the_state(self) -> None:
        graph = Graph([job("a", self.calls.fail()), job("b", self.calls.ok(), ["a"])])
        self.executor(graph).run("r1")
        self.assertIs(self.state.status("b"), Status.SKIPPED)
        self.assertEqual(self.state.entry("b")["error"], "dependency a did not succeed")

    def test_executor_can_run_twice(self) -> None:
        executor = self.executor(chain(self.calls, "a", "b"))
        first = executor.run("r1")
        second = executor.run("r2")
        self.assertEqual(len(first), 2)
        self.assertEqual(len(second), 2)
        self.assertEqual(self.metrics.counter("jobs.succeeded"), 4)

    def test_invalid_settings(self) -> None:
        with self.assertRaises(ValueError):
            Executor(Graph(), workers=0)
        with self.assertRaises(ValueError):
            Executor(Graph(), checkpoint_interval=-1)


class ParallelExecutorTests(ExecutorTests):
    """The same behaviour with several workers."""

    workers = 4
