import unittest

from jobrunner.graph import Graph
from jobrunner.plan import Wave, build_plan, render_plan
from tests.helpers import Calls, chain, diamond, job


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = Calls()

    def test_diamond_waves(self) -> None:
        waves = build_plan(diamond(self.calls))
        self.assertEqual(waves, [Wave(1, ("fetch",)), Wave(2, ("left", "right")), Wave(3, ("merge",))])

    def test_done_jobs_are_left_out(self) -> None:
        waves = build_plan(chain(self.calls, "a", "b", "c"), done={"a"})
        self.assertEqual([w.jobs for w in waves], [("b",), ("c",)])

    def test_independent_jobs_share_a_wave(self) -> None:
        graph = Graph([job("x", self.calls.ok()), job("y", self.calls.ok(), priority=1), job("z", self.calls.ok(), ["x"])])
        self.assertEqual([w.jobs for w in build_plan(graph)], [("y", "x"), ("z",)])

    def test_render(self) -> None:
        self.assertEqual(render_plan([]), "nothing to run")
        text = render_plan(build_plan(diamond(self.calls)))
        self.assertIn("wave 2: left, right", text)
        self.assertTrue(text.endswith("4 job(s) in 3 wave(s)"))
