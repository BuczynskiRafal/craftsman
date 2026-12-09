import unittest

from metricsd.errors import QueryError
from metricsd.query.engine import QueryEngine
from tests.helpers import MINUTE, SECOND, T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")
REQS = key("requests_total", host="a")


class EngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = make_store(
            {
                CPU_A: [(T0 + i * MINUTE, v) for i, v in enumerate([0.2, 0.4, 0.6, 0.8, 1.0])],
                CPU_B: [(T0 + 30 * SECOND, 0.1)],
                REQS: [(T0, 100.0), (T0 + MINUTE, 160.0), (T0 + 2 * MINUTE, 10.0), (T0 + 3 * MINUTE, 70.0)],
            }
        )
        self.engine = QueryEngine(self.store)

    def test_instant_selector_takes_last_point_in_lookback(self) -> None:
        results = self.engine.run("cpu", end_ms=T0 + 150 * SECOND)
        self.assertEqual([(r.key, r.value) for r in results], [(CPU_A, 0.6), (CPU_B, 0.1)])

    def test_lookback_drops_stale_series(self) -> None:
        results = self.engine.run("cpu", end_ms=T0 + 400 * SECOND)
        self.assertEqual([r.key for r in results], [CPU_A])

    def test_matchers(self) -> None:
        results = self.engine.run('cpu{host="b"}', end_ms=T0 + MINUTE)
        self.assertEqual([r.key for r in results], [CPU_B])

    def test_function_over_window(self) -> None:
        results = self.engine.run("avg(cpu[3m])", end_ms=T0 + 5 * MINUTE)
        self.assertAlmostEqual(results[0].value, 0.8)
        self.assertEqual(results[0].points, 3)
        self.assertEqual(results[0].ts, T0 + 4 * MINUTE)

    def test_window_is_half_open(self) -> None:
        results = self.engine.run('count(cpu{host="a"}[2m])', end_ms=T0 + 2 * MINUTE)
        self.assertEqual(results[0].value, 2.0)

    def test_sub_second_window(self) -> None:
        results = self.engine.run('count(cpu{host="a"}[500ms])', end_ms=T0 + MINUTE + 499)
        self.assertEqual(results[0].value, 1.0)

    def test_rate_is_per_second_and_handles_counter_reset(self) -> None:
        results = self.engine.run("rate(requests_total[5m])", end_ms=T0 + 200 * SECOND)
        self.assertAlmostEqual(results[0].value, (60 + 10 + 60) / 180)

    def test_quantile(self) -> None:
        results = self.engine.run('quantile(0.5, cpu{host="a"}[10m])', end_ms=T0 + 290 * SECOND)
        self.assertAlmostEqual(results[0].value, 0.6)

    def test_range_selector_needs_a_function(self) -> None:
        with self.assertRaises(QueryError):
            self.engine.run("cpu[5m]", end_ms=T0)

    def test_unknown_function_and_arity(self) -> None:
        with self.assertRaises(QueryError):
            self.engine.run("p99(cpu[5m])", end_ms=T0)
        with self.assertRaises(QueryError):
            self.engine.run("quantile(cpu[5m])", end_ms=T0)

    def test_series_without_points_in_window_are_skipped(self) -> None:
        self.assertEqual(self.engine.run("max(cpu[1m])", end_ms=T0 + 10000 * SECOND), [])

    def test_run_many_keeps_the_order_of_the_queries(self) -> None:
        results = self.engine.run_many(['max(cpu{host="a"}[3m])', 'min(cpu{host="a"}[3m])', "cpu"], T0 + 3 * MINUTE)
        self.assertEqual([[r.value for r in rs] for rs in results], [[0.6], [0.2], [0.6, 0.1]])
        self.assertEqual(results[0][0].points, 3)

    def test_run_many_reads_the_store_again_next_time(self) -> None:
        self.engine.run_many(["max(cpu[3m])"], T0 + 3 * MINUTE)
        self.store.append(CPU_A, T0 + 2 * MINUTE + SECOND, 5.0)
        self.assertEqual(self.engine.run_many(['max(cpu{host="a"}[3m])'], T0 + 3 * MINUTE)[0][0].value, 5.0)

    def test_str(self) -> None:
        result = self.engine.run('max(cpu{host="a"}[10m])', end_ms=T0 + 10 * MINUTE)[0]
        self.assertEqual(str(result), 'cpu{host="a"} 1')


if __name__ == "__main__":
    unittest.main()
