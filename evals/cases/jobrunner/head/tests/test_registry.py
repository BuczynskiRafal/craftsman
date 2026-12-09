import unittest

from jobrunner.errors import JobDefinitionError
from jobrunner.registry import Registry
from jobrunner.retry import RetryPolicy


class RegistryTests(unittest.TestCase):
    def test_decorator(self) -> None:
        registry = Registry()

        @registry.job()
        def fetch_data(ctx):
            """Download the data."""
            return 1

        @registry.job(deps=["fetch-data"], retry=RetryPolicy(max_attempts=3))
        def transform(ctx):
            return 2

        self.assertEqual(registry.names(), ["fetch-data", "transform"])
        graph = registry.graph()
        self.assertEqual(graph.get("fetch-data").description, "Download the data.")
        self.assertEqual(graph.get("transform").retry.max_attempts, 3)
        self.assertIn("transform", registry)
        self.assertEqual(len(registry), 2)
        self.assertEqual(fetch_data(None), 1)

    def test_duplicate(self) -> None:
        registry = Registry()
        registry.job(name="a")(lambda ctx: None)
        with self.assertRaises(JobDefinitionError):
            registry.job(name="a")(lambda ctx: None)

    def test_graph_validates(self) -> None:
        registry = Registry()
        registry.job(name="a", deps=["missing"])(lambda ctx: None)
        with self.assertRaises(JobDefinitionError):
            registry.graph()
