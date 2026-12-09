import json
import os
import unittest

from metricsd.config import DEFAULTS, Config, from_dict, load_config, merge_defaults
from metricsd.errors import ConfigError
from metricsd.retention import RetentionPolicy
from metricsd.timeutil import parse_duration
from tests.helpers import HOUR, MINUTE, SECOND, TempDirTestCase


class FromDictTests(unittest.TestCase):
    def test_defaults(self) -> None:
        config = from_dict({})
        self.assertEqual(config.tick_ms, 15 * SECOND)
        self.assertEqual(config.rollup_widths_ms, (5 * MINUTE, HOUR))
        self.assertEqual(config.retention, RetentionPolicy())
        self.assertIsNone(config.max_age_ms)
        self.assertEqual(config.max_future_ms, 5 * MINUTE)
        self.assertIsNone(config.rules_path)
        self.assertEqual(config.alert_every_ms, MINUTE)
        self.assertEqual(config.save_every_ms, MINUTE)

    def test_values(self) -> None:
        config = from_dict(
            {
                "tick": "30s",
                "rollups": ["1h", "1m"],
                "retention": {"raw": "2d", "rollups": "30d"},
                "ingest": {"max_age": "1h"},
                "alerts": {"rules": "rules.json", "every": "2m"},
            },
            base_dir="/etc/metricsd",
        )
        self.assertEqual(config.tick_ms, 30 * SECOND)
        self.assertEqual(config.rollup_widths_ms, (MINUTE, HOUR))
        self.assertEqual(config.retention.raw_max_age, parse_duration("2d"))
        self.assertEqual(config.max_age_ms, HOUR)
        self.assertEqual(config.max_future_ms, 5 * MINUTE)
        self.assertEqual(config.rules_path, os.path.normpath("/etc/metricsd/rules.json"))
        self.assertEqual(config.alert_every_ms, 2 * MINUTE)

    def test_durations_are_integer_milliseconds(self) -> None:
        config = from_dict({"tick": "1.5s", "rollups": ["90s"]})
        self.assertEqual(config.tick_ms, 1500)
        self.assertEqual(config.rollup_widths_ms, (90 * SECOND,))
        self.assertIsInstance(config.tick_ms, int)

    def test_errors(self) -> None:
        bad = [
            {"unknown": 1},
            {"tick": "fast"},
            {"tick": "0s"},
            {"rollups": "5m"},
            {"ingest": {"max_age": "1h", "other": 1}},
            {"ingest": "1h"},
            {"retention": {"raw": "1d", "extra": "x"}},
            {"retention": []},
        ]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(ConfigError):
                from_dict(data)

    def test_merge_does_not_change_defaults(self) -> None:
        before = json.dumps(DEFAULTS, sort_keys=True)
        merge_defaults({"ingest": {"max_age": "1h"}, "alerts": {"every": "5m"}})
        self.assertEqual(json.dumps(DEFAULTS, sort_keys=True), before)


class LoadTests(TempDirTestCase):
    def test_paths_are_relative_to_the_file(self) -> None:
        path = self.write("metricsd.json", json.dumps({"data": "data/m.json", "alerts": {"silences": "s.json"}}))
        config = load_config(path)
        self.assertEqual(config.data_path, os.path.join(self.dir, "data", "m.json"))
        self.assertEqual(config.silences_path, os.path.join(self.dir, "s.json"))

    def test_no_file_means_defaults(self) -> None:
        self.assertEqual(load_config(None), Config(data_path="metrics.json"))

    def test_bad_files(self) -> None:
        with self.assertRaises(ConfigError):
            load_config(self.path("missing.json"))
        with self.assertRaises(ConfigError):
            load_config(self.write("bad.json", "{"))
        with self.assertRaises(ConfigError):
            load_config(self.write("list.json", "[]"))


if __name__ == "__main__":
    unittest.main()
