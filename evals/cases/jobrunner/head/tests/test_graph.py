import unittest

from jobrunner.errors import CycleError, JobDefinitionError
from jobrunner.graph import Graph
from tests.helpers import Calls, chain, diamond, job


class GraphTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = Calls()

    def test_topological_order_of_a_chain(self) -> None:
        graph = chain(self.calls, "a", "b", "c")
        self.assertEqual([j.name for j in graph.topological_order()], ["a", "b", "c"])

    def test_order_breaks_ties_by_priority_then_declaration(self) -> None:
        graph = Graph(
            [
                job("low", self.calls.ok()),
                job("high", self.calls.ok(), priority=5),
                job("other", self.calls.ok()),
            ]
        )
        self.assertEqual([j.name for j in graph.topological_order()], ["high", "low", "other"])

    def test_diamond(self) -> None:
        order = [j.name for j in diamond(self.calls).topological_order()]
        self.assertEqual(order, ["fetch", "left", "right", "merge"])

    def test_cycle_is_reported(self) -> None:
        graph = Graph([job("a", self.calls.ok(), ["b"]), job("b", self.calls.ok(), ["a"]), job("c", self.calls.ok())])
        with self.assertRaises(CycleError) as ctx:
            graph.validate()
        self.assertEqual(ctx.exception.names, ["a", "b"])

    def test_unknown_dependency(self) -> None:
        graph = Graph([job("a", self.calls.ok(), ["missing"])])
        with self.assertRaises(JobDefinitionError):
            graph.validate()
        graph.validate(allow_external=True)

    def test_duplicate_job(self) -> None:
        graph = Graph([job("a", self.calls.ok())])
        with self.assertRaises(JobDefinitionError):
            graph.add(job("a", self.calls.ok()))

    def test_ready(self) -> None:
        graph = diamond(self.calls)
        self.assertEqual([j.name for j in graph.ready(set())], ["fetch"])
        self.assertEqual([j.name for j in graph.ready({"fetch"})], ["left", "right"])
        self.assertEqual([j.name for j in graph.ready({"fetch", "left"})], ["right"])
        self.assertEqual([j.name for j in graph.ready({"fetch", "left", "right", "merge"})], [])

    def test_ready_leaves_out_running_jobs(self) -> None:
        graph = diamond(self.calls)
        self.assertEqual([j.name for j in graph.ready({"fetch"}, running={"left"})], ["right"])
        self.assertEqual([j.name for j in graph.ready(set(), running={"fetch"})], [])

    def test_ready_uses_priority(self) -> None:
        graph = Graph([job("a", self.calls.ok()), job("b", self.calls.ok(), priority=3), job("c", self.calls.ok(), ["a"])])
        self.assertEqual([j.name for j in graph.ready(set())], ["b", "a"])
        self.assertEqual([j.name for j in graph.ready({"a", "b"})], ["c"])

    def test_remaining(self) -> None:
        graph = diamond(self.calls)
        self.assertEqual(graph.remaining({"fetch", "right"}), ["left", "merge"])

    def test_descendants_and_ancestors(self) -> None:
        graph = diamond(self.calls)
        self.assertEqual(graph.descendants("fetch"), {"left", "right", "merge"})
        self.assertEqual(graph.descendants("left"), {"merge"})
        self.assertEqual(graph.ancestors("merge"), {"fetch", "left", "right"})

    def test_subgraph_keeps_external_deps(self) -> None:
        sub = diamond(self.calls).subgraph(["left", "merge"])
        self.assertEqual(sub.names(), ["left", "merge"])
        self.assertEqual(sub.external_deps(), {"fetch", "right"})
        self.assertEqual(sub.dependents("left"), ["merge"])
        with self.assertRaises(KeyError):
            diamond(self.calls).subgraph(["nope"])

    def test_get_unknown(self) -> None:
        with self.assertRaises(KeyError):
            Graph().get("x")
