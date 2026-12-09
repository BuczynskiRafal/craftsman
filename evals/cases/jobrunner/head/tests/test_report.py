import unittest

from jobrunner.graph import Graph
from jobrunner.report import render_run, render_status, render_summary_line
from jobrunner.result import JobResult
from jobrunner.state import StateFile
from jobrunner.status import Status
from jobrunner.summary import summarize
from tests.helpers import Calls, job


class ReportTests(unittest.TestCase):
    def test_render_run(self) -> None:
        results = [
            JobResult("build", Status.SUCCEEDED, 1, 0.0, 2.0),
            JobResult("test", Status.FAILED, 2, 2.0, 5.0, error="AssertionError"),
            JobResult.skipped("deploy", 5.0, "dependency test did not succeed"),
        ]
        text = render_run(summarize("r1", results), results)
        lines = text.splitlines()
        self.assertEqual(lines[0], "run r1")
        self.assertTrue(lines[2].startswith("+  build"))
        self.assertIn("!  test    failed", text)
        self.assertIn("FAILED: 1 succeeded, 1 failed, 1 skipped, 0 cancelled, 1 retries in 5.0s", text)

    def test_render_status(self) -> None:
        calls = Calls()
        graph = Graph([job("build", calls.ok()), job("test", calls.ok(), ["build"])])
        state = StateFile("unused.json")
        state.begin_run("r1")
        state.set_result(JobResult("build", Status.SUCCEEDED, 1, 0.0, 0.0))
        state.set_result(JobResult("gone", Status.FAILED, 1, 0.0, 0.0))
        text = render_status(graph, state)
        self.assertIn("+  build  succeeded  1      1970-01-01T00:00:00Z  r1", text)
        self.assertIn("   test   pending", text)
        self.assertIn("not in the jobfile any more: gone", text)

    def test_summary_line(self) -> None:
        summary = summarize("r1", [JobResult("a", Status.SUCCEEDED, 1, 0.0, 1.0)])
        self.assertEqual(render_summary_line(summary), "r1 ok 1/1 last=a")
