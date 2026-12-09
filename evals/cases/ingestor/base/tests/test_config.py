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

    def test_full(self):
        data = {
            **MINIMAL,
            "schema": {"fields": [{"name": "id", "type": "int"}]},
            "on_invalid": "fail",
            "transforms": [{"op": "strip", "fields": ["id"]}],
            "dedup": {"keys": ["id"]},
            "enrich": {"table": "/abs/t.csv", "table_key": "id", "key": "cid", "fields": ["name"]},
            "rejects": "rej.jsonl",
            "report": {"path": "r.json", "sample": 3},
        }
        config = config_from_dict(data, self.tmp)
        self.assertEqual(config.schema.names(), ["id"])
        self.assertEqual(config.dedup.keep, "last")
        self.assertEqual(config.enrich.table, Path("/abs/t.csv"))
        self.assertEqual(config.enrich.fields, ("name",))
        self.assertEqual(config.rejects, self.tmp / "rej.jsonl")
        self.assertEqual(config.report.sample, 3)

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
