import unittest

from jobrunner.clock import FakeClock
from jobrunner.errors import HookError
from jobrunner.executor import SequentialExecutor
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.metrics import Metrics
from jobrunner.state import StateFile
from jobrunner.status import Status
from tests.helpers import Calls, chain, diamond, job, retrying


class ExecutorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = Calls()
        self.clock = FakeClock()
        self.hooks = HookManager()
        self.metrics = Metrics()
        self.state = StateFile("unused.json")

    def executor(self, graph: Graph, fail_fast: bool = False) -> SequentialExecutor:
        return SequentialExecutor(graph, self.hooks, self.metrics, self.state, self.clock, fail_fast)

    def test_runs_in_topological_order(self) -> None:
        results = self.executor(diamond(self.calls)).run("r1")
        self.assertEqual(self.calls.names(), ["fetch", "left", "right", "merge"])
        self.assertEqual([r.name for r in results], ["fetch", "left", "right", "merge"])
        self.assertTrue(all(r.ok for r in results))
        self.assertEqual(self.metrics.counter("jobs.succeeded"), 4)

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
        self.assertEqual(self.calls.names(), ["a", "d"])
        self.assertEqual(self.metrics.counter("jobs.skipped"), 2)

    def test_fail_fast_cancels_the_rest(self) -> None:
        graph = Graph([job("a", self.calls.fail()), job("b", self.calls.ok()), job("c", self.calls.ok())])
        results = self.executor(graph, fail_fast=True).run("r1")
        self.assertEqual([r.status for r in results], [Status.FAILED, Status.CANCELLED, Status.CANCELLED])
        self.assertEqual(self.calls.names(), ["a"])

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

    def test_state_is_updated(self) -> None:
        self.executor(chain(self.calls, "a", "b")).run("r9")
        self.assertIs(self.state.status("b"), Status.SUCCEEDED)
        self.assertEqual(self.state.entry("a")["run_id"], "r9")

    def test_durations_use_the_clock(self) -> None:
        graph = Graph([job("slow", self.calls.slow(4.0))])
        [result] = self.executor(graph).run("r1")
        self.assertEqual(result.duration, 4.0)
        self.assertEqual(self.metrics.timer("job.duration").total, 4.0)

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
