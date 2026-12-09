from pathlib import Path

from ingestor.config import config_from_dict, load_config
from ingestor.errors import ConfigError

from .helpers import TempDirTestCase

MINIMAL = {"input": {"path": "in.csv"}, "output": {"path": "out.jsonl"}}


class ConfigTest(TempDirTestCase):
    def test_minimal(self):
        config = config_from_dict(MINIMAL, self.tmp)
        self.assertEqual(config.input.path, self.tmp / "in.csv")
        self.assertEqual(config.output.columns, "first")
        self.assertIsNone(config.schema)
        self.assertIsNone(config.dedup)
        self.assertEqual(config.report.sample, 0)
        self.assertTrue(config.report.stages)
        self.assertIsNone(config.checkpoint)

    def test_full(self):
        data = {
            **MINIMAL,
            "schema": {"fields": [{"name": "id", "type": "int"}]},
            "on_invalid": "fail",
            "transforms": [{"op": "strip", "fields": ["id"]}],
            "dedup": {"keys": ["id"]},
            "enrich": {"table": "/abs/t.csv", "table_key": "id", "key": "cid", "fields": ["name"],
                       "refresh_seconds": 30},
            "rejects": "rej.jsonl",
            "report": {"path": "r.json", "sample": 3, "stages": False},
        }
        config = config_from_dict(data, self.tmp)
        self.assertEqual(config.schema.names(), ["id"])
        self.assertEqual(config.dedup.keep, "last")
        self.assertEqual(config.enrich.table, Path("/abs/t.csv"))
        self.assertEqual(config.enrich.fields, ("name",))
        self.assertEqual(config.rejects, self.tmp / "rej.jsonl")
        self.assertEqual(config.report.sample, 3)
        self.assertFalse(config.report.stages)
        self.assertEqual(config.enrich.refresh_seconds, 30.0)

    def test_checkpoint(self):
        config = config_from_dict({**MINIMAL, "checkpoint": {"path": "c.json"}}, self.tmp)
        self.assertEqual(config.checkpoint.path, self.tmp / "c.json")
        self.assertEqual(config.checkpoint.every, 10000)
        config = config_from_dict({**MINIMAL, "checkpoint": {"path": "c", "every": 5}}, self.tmp)
        self.assertEqual(config.checkpoint.every, 5)

    def test_checkpoint_conflicts(self):
        for extra in (
            {"dedup": {"keys": ["id"]}},
            {"dedup": {"keys": ["id"], "keep": "first"}},
            {"schema": {"fields": [{"name": "id", "type": "int", "unique": True}]}},
            {"output": {"path": "o.csv", "columns": "union"}},
        ):
            with self.subTest(extra=extra), self.assertRaises(ConfigError):
                config_from_dict({**MINIMAL, **extra, "checkpoint": {"path": "c.json"}}, self.tmp)

    def test_errors(self):
        bad = [
            [],
            {"output": {"path": "o.csv"}},
            {**MINIMAL, "extra": 1},
            {**MINIMAL, "input": {"path": ""}},
            {**MINIMAL, "input": {"path": "a", "on_error": "ignore"}},
            {**MINIMAL, "output": {"path": "o", "columns": "all"}},
            {**MINIMAL, "dedup": {"keep": "newest"}},
            {**MINIMAL, "enrich": {"table": "t.csv"}},
            {**MINIMAL, "report": {"sample": -1}},
            {**MINIMAL, "transforms": {}},
            {**MINIMAL, "on_invalid": "skip"},
            {**MINIMAL, "checkpoint": {"every": 5}},
            {**MINIMAL, "checkpoint": {"path": "c", "every": 0}},
            {**MINIMAL, "report": {"stages": "yes"}},
            {**MINIMAL, "enrich": {"table": "t", "table_key": "id", "key": "k", "refresh_seconds": -1}},
        ]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(ConfigError):
                config_from_dict(data, self.tmp)

    def test_load_config_resolves_against_file(self):
        path = self.write_json("sub/p.json", MINIMAL)
        config = load_config(path)
        self.assertEqual(config.input.path, self.tmp / "sub" / "in.csv")

    def test_load_errors(self):
        with self.assertRaises(ConfigError):
            load_config(self.tmp / "nope.json")
        with self.assertRaises(ConfigError):
            load_config(self.write_text("bad.json", "{"))
