import unittest

from metricsd.errors import ConfigError
from metricsd.retention import DEFAULT_RAW_MAX_AGE, DEFAULT_ROLLUP_MAX_AGE, RetentionPolicy
from metricsd.rollup import RollupRow, RollupStore
from metricsd.timeutil import parse_duration
from tests.helpers import MINUTE, T0, key, make_store

CPU_A = key("cpu", host="a")


class FromConfigTests(unittest.TestCase):
    def test_defaults(self) -> None:
        policy = RetentionPolicy.from_config({})
        self.assertEqual(policy.raw_max_age, DEFAULT_RAW_MAX_AGE)
        self.assertEqual(policy.rollup_max_age, DEFAULT_ROLLUP_MAX_AGE)

    def test_durations(self) -> None:
        policy = RetentionPolicy.from_config({"raw": "2d", "rollups": "30d"})
        self.assertEqual(policy.raw_max_age, parse_duration("2d"))
        self.assertEqual(policy.rollup_max_age, parse_duration("30d"))

    def test_errors(self) -> None:
        with self.assertRaises(ConfigError):
            RetentionPolicy.from_config({"raw": "1d", "other": "1d"})
        with self.assertRaises(ConfigError):
            RetentionPolicy.from_config({"raw": "30d", "rollups": "1d"})


class ApplyTests(unittest.TestCase):
    def test_removes_old_points_and_rows(self) -> None:
        policy = RetentionPolicy(raw_max_age=parse_duration("1h"), rollup_max_age=parse_duration("1d"))
        now = T0 + parse_duration("2d")
        store = make_store({CPU_A: [(T0, 1.0), (now - parse_duration("2h"), 2.0), (now - parse_duration("10m"), 3.0)]})
        rollups = RollupStore()
        rollups.update(
            CPU_A,
            [
                RollupRow(T0, T0 + 5 * MINUTE, 1, 1.0, 1.0, 1.0, 1.0),
                RollupRow(now - 10 * MINUTE, now - 5 * MINUTE, 1, 1.0, 1.0, 1.0, 1.0),
            ],
        )
        self.assertEqual(policy.preview(store, now), 2)
        report = policy.apply(store, rollups, now)
        self.assertEqual((report.raw_removed, report.rollups_removed), (2, 1))
        self.assertEqual([v for _, v in store.range(CPU_A)], [3.0])
        self.assertEqual(report.raw_cutoff, now - parse_duration("1h"))

    def test_without_rollups(self) -> None:
        policy = RetentionPolicy(raw_max_age=parse_duration("1h"))
        store = make_store({CPU_A: [(T0, 1.0)]})
        report = policy.apply(store, None, T0 + parse_duration("3h"))
        self.assertEqual((report.raw_removed, report.rollups_removed), (1, 0))


if __name__ == "__main__":
    unittest.main()
