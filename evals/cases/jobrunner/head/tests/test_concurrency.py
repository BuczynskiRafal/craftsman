"""Behaviour that only exists with more than one worker."""

import json
import threading

from jobrunner.clock import FakeClock
from jobrunner.executor import Executor
from jobrunner.graph import Graph
from jobrunner.hooks import HookManager
from jobrunner.metrics import Metrics
from jobrunner.state import StateFile
from jobrunner.status import Status
from tests.helpers import Calls, Gate, TempDirCase, job


class ConcurrencyTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.calls = Calls()
        self.clock = FakeClock()
        self.hooks = HookManager()
        self.metrics = Metrics()
        self.state = StateFile(self.tmp / "state.json")
        self.state.begin_run("r1")

    def executor(self, graph: Graph, workers: int, **kwargs) -> Executor:
        return Executor(
            graph, hooks=self.hooks, metrics=self.metrics, state=self.state, clock=self.clock, workers=workers, **kwargs
        )

    def test_independent_jobs_run_at_the_same_time(self) -> None:
        barrier = threading.Barrier(3, timeout=2.0)

        def meet(ctx):
            barrier.wait()
            return ctx.worker

        graph = Graph([job(name, meet) for name in ("a", "b", "c")])
        results = self.executor(graph, workers=3).run("r1")
        self.assertTrue(all(r.ok for r in results), [r.error for r in results])
        self.assertEqual(len({r.worker for r in results}), 3)

    def test_dependents_wait_for_their_dependencies(self) -> None:
        finished = set()
        lock = threading.Lock()

        def step(ctx):
            with lock:
                missing = [dep for dep in ctx.upstream if dep not in finished]
                finished.add(ctx.name)
            return missing

        names = [f"j{i}" for i in range(12)]
        jobs = [job(name, step, [names[i - 1]] if i % 3 else []) for i, name in enumerate(names)]
        results = self.executor(Graph(jobs), workers=4).run("r1")
        self.assertEqual(len(results), 12)
        self.assertTrue(all(r.ok and r.output == [] for r in results))

    def test_results_come_back_in_finish_order(self) -> None:
        gate = Gate()

        def opener(ctx):
            gate.open()
            return 3

        graph = Graph(
            [job("first", self.calls.gated(gate, 1)), job("second", self.calls.ok(2)), job("third", opener, ["second"])]
        )
        results = self.executor(graph, workers=2).run("r1")
        names = [r.name for r in results]
        self.assertLess(names.index("second"), names.index("first"))
        self.assertTrue(all(r.ok for r in results))

    def test_no_more_than_workers_jobs_at_once(self) -> None:
        gate = Gate()
        started = []
        lock = threading.Lock()
        seen_when_full = []

        def on_start(event, **payload):
            with lock:
                started.append(payload["job"].name)
                if len(started) == 2:
                    seen_when_full.extend(started)
                    gate.open()

        self.hooks.register("job_start", on_start)
        graph = Graph([job(name, self.calls.gated(gate)) for name in ("a", "b", "c")])
        results = self.executor(graph, workers=2).run("r1")
        self.assertEqual(sorted(seen_when_full), ["a", "b"])
        self.assertTrue(all(r.ok for r in results))
        self.assertEqual(sorted(started), ["a", "b", "c"])

    def test_counters_add_up(self) -> None:
        graph = Graph([job(f"j{i}", self.calls.ok()) for i in range(40)])
        self.executor(graph, workers=8).run("r1")
        self.assertEqual(self.metrics.counter("jobs.started"), 40)
        self.assertEqual(self.metrics.counter("jobs.succeeded"), 40)
        self.assertEqual(self.metrics.timer("job.duration").count, 40)

    def test_hooks_are_called_from_workers(self) -> None:
        threads = set()
        lock = threading.Lock()

        def record(event, **payload):
            with lock:
                threads.add(threading.current_thread().name)

        self.hooks.register("job_success", record)
        graph = Graph([job(f"j{i}", self.calls.ok()) for i in range(6)])
        self.executor(graph, workers=3).run("r1")
        self.assertTrue(threads)
        self.assertTrue(all(name.startswith("jobrunner") for name in threads))

    def test_checkpoint_after_every_job(self) -> None:
        seen = {}

        def look(ctx):
            seen.update(json.loads(self.state.path.read_text(encoding="utf-8")))
            return None

        graph = Graph([job("first", self.calls.ok()), job("second", look, ["first"])])
        self.executor(graph, workers=2, checkpoint_interval=0).run("r1")
        self.assertTrue(seen["in_progress"])
        self.assertEqual(seen["jobs"]["first"]["status"], "succeeded")
        self.assertEqual(seen["last_run"], "r1")

    def test_checkpoint_interval(self) -> None:
        checkpoints = []
        original = self.state.checkpoint

        def counting():
            checkpoints.append(self.clock.monotonic())
            return original()

        self.state.checkpoint = counting
        names = ["a", "b", "c", "d", "e"]
        jobs = [job(name, self.calls.slow(4.0), [names[i - 1]] if i else []) for i, name in enumerate(names)]
        self.executor(Graph(jobs), workers=2, checkpoint_interval=10.0).run("r1")
        self.assertEqual(checkpoints, [12.0])

    def test_running_jobs_are_marked_in_the_state(self) -> None:
        seen = []

        def look(ctx):
            seen.append(self.state.status(ctx.name))
            return None

        self.executor(Graph([job("a", look)]), workers=2).run("r1")
        self.assertEqual(seen, [Status.RUNNING])
        self.assertIs(self.state.status("a"), Status.SUCCEEDED)

    def test_shared_fake_clock(self) -> None:
        graph = Graph([job(f"j{i}", self.calls.slow(1.0)) for i in range(10)])
        results = self.executor(graph, workers=5).run("r1")
        self.assertEqual(self.clock.monotonic(), 10.0)
        self.assertGreaterEqual(sum(r.duration for r in results), 10.0)

    def test_failure_in_one_branch_does_not_stop_the_other(self) -> None:
        graph = Graph(
            [
                job("left", self.calls.fail()),
                job("left-2", self.calls.ok(), ["left"]),
                job("left-3", self.calls.ok(), ["left-2"]),
                job("right", self.calls.ok()),
                job("right-2", self.calls.ok(), ["right"]),
                job("join", self.calls.ok(), ["left-3", "right-2"]),
            ]
        )
        results = {r.name: r.status for r in self.executor(graph, workers=3).run("r1")}
        self.assertEqual(
            results,
            {
                "left": Status.FAILED,
                "left-2": Status.SKIPPED,
                "left-3": Status.SKIPPED,
                "right": Status.SUCCEEDED,
                "right-2": Status.SUCCEEDED,
                "join": Status.SKIPPED,
            },
        )
        self.assertEqual(self.metrics.counter("jobs.skipped"), 3)

    def test_every_dependent_gets_the_output(self) -> None:
        seen = []
        lock = threading.Lock()

        def reader(ctx):
            with lock:
                seen.append(dict(ctx.upstream))
            return None

        graph = Graph(
            [job("source", self.calls.ok({"rows": 3}))] + [job(f"r{i}", reader, ["source"]) for i in range(5)]
        )
        self.executor(graph, workers=5).run("r1")
        self.assertEqual(seen, [{"source": {"rows": 3}}] * 5)

    def test_every_job_has_exactly_one_result(self) -> None:
        names = [f"j{i}" for i in range(30)]
        jobs = []
        for i, name in enumerate(names):
            deps = [names[i - 1]] if i % 5 else []
            func = self.calls.fail() if i == 7 else self.calls.ok()
            jobs.append(job(name, func, deps))
        results = self.executor(Graph(jobs), workers=6).run("r1")
        self.assertEqual(sorted(r.name for r in results), sorted(names))
        statuses = {r.name: r.status for r in results}
        self.assertIs(statuses["j7"], Status.FAILED)
        self.assertEqual([n for n in names if statuses[n] is Status.SKIPPED], ["j8", "j9"])
