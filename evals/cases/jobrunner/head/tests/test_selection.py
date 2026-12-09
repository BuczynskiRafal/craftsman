import unittest

from jobrunner.errors import SelectionError
from jobrunner.graph import Graph
from jobrunner.selection import describe_selection, select
from tests.helpers import Calls, job


class SelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        calls = Calls()
        self.graph = Graph(
            [
                job("fetch", calls.ok(), tags={"io"}),
                job("clean", calls.ok(), ["fetch"]),
                job("report", calls.ok(), ["clean"], tags={"nightly"}),
                job("lint", calls.ok(), tags={"ci"}),
            ]
        )

    def test_all(self) -> None:
        self.assertEqual(select(self.graph), ["fetch", "clean", "report", "lint"])

    def test_names_with_and_without_deps(self) -> None:
        self.assertEqual(select(self.graph, ["report"]), ["fetch", "clean", "report"])
        self.assertEqual(select(self.graph, ["report"], with_deps=False), ["report"])

    def test_tags_and_exclude(self) -> None:
        self.assertEqual(select(self.graph, tags=["nightly"], exclude=["fetch"]), ["clean", "report"])
        self.assertEqual(select(self.graph, ["lint"], tags=["io"]), ["fetch", "lint"])

    def test_unknown(self) -> None:
        with self.assertRaises(SelectionError):
            select(self.graph, ["nope"])
        with self.assertRaises(SelectionError):
            select(self.graph, tags=["weekly"])

    def test_describe(self) -> None:
        self.assertEqual(describe_selection(self.graph, ["lint"]), "1 job(s) selected, 3 left out")
        self.assertEqual(describe_selection(self.graph, self.graph.names()), "4 job(s) selected")
