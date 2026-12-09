import json

from ingestor.config import config_from_dict
from ingestor.errors import ReaderError
from ingestor.pipeline import describe, run_pipeline

from .helpers import FakeClock, TempDirTestCase


class PipelineTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.write_csv(
            "orders.csv",
            ["order_id", "customer", "email", "qty", "status"],
            [
                ["1", "c1", " ANN@X.COM ", "2", "open"],
                ["2", "c2", "bo@x.com", "x", "open"],
                ["3", "c1", "ann@x.com", "1", "deleted"],
                ["4", "c3", "cy@x.com", "5", "open"],
                ["1", "c1", "ann@x.com", "3", "open"],
            ],
        )
        self.write_csv("customers.csv", ["id", "name", "tier"], [["c1", "Ann", "gold"], ["c2", "Bo", "free"]])

    def config(self, **overrides):
        data = {
            "input": {"path": "orders.csv"},
            "schema": {"fields": [{"name": "order_id", "type": "int", "required": True},
                                  {"name": "qty", "type": "int"}]},
            "transforms": [
                {"op": "strip", "fields": ["email"]},
                {"op": "lower", "fields": ["email"]},
                {"op": "filter", "field": "status", "cmp": "ne", "value": "deleted"},
            ],
            "dedup": {"keys": ["order_id"]},
            "enrich": {"table": "customers.csv", "table_key": "id", "key": "customer",
                       "fields": ["name"], "prefix": "customer_"},
            "output": {"path": "out/orders.jsonl"},
            "rejects": "out/rejects.jsonl",
        }
        data.update(overrides)
        return config_from_dict(data, self.tmp)

    def test_full_run(self):
        report = run_pipeline(self.config(), clock=FakeClock(step=0.5))
        rows = self.read_jsonl(self.tmp / "out" / "orders.jsonl")
        self.assertEqual([(r["order_id"], r["qty"]) for r in rows], [(1, 3), (4, 5)])
        self.assertEqual(rows[0]["email"], "ann@x.com")
        self.assertEqual(rows[0]["customer_name"], "Ann")
        self.assertNotIn("customer_name", rows[1])
        self.assertEqual(report.records_in, 5)
        self.assertEqual(report.records_out, 2)
        self.assertEqual(report.rejected, 1)
        self.assertEqual(report.duplicates_removed, 1)
        self.assertEqual(report.enriched, 1)
        self.assertEqual(report.lookup_missing, 1)
        self.assertEqual(report.duration_ms, 500.0)
        rejects = self.read_jsonl(self.tmp / "out" / "rejects.jsonl")
        self.assertEqual([r["index"] for r in rejects], [1])

    def test_csv_output(self):
        config = self.config(output={"path": "out/orders.csv"}, enrich=None, dedup=None)
        run_pipeline(config)
        rows = self.read_csv(self.tmp / "out" / "orders.csv")
        self.assertEqual([r["order_id"] for r in rows], ["1", "4", "1"])
        self.assertEqual(list(rows[0]), ["order_id", "customer", "email", "qty", "status"])

    def test_without_schema(self):
        config = self.config(schema=None, transforms=[], dedup=None, enrich=None, rejects=None)
        report = run_pipeline(config)
        self.assertEqual(report.records_out, 5)

    def test_report_file_and_sample(self):
        config = self.config(report={"path": "out/report.json", "sample": 1})
        report = run_pipeline(config)
        self.assertEqual(len(report.sample), 1)
        self.assertEqual(report.sample[0]["order_id"], 1)
        data = json.loads((self.tmp / "out" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(data["records_in"], 5)
        self.assertEqual(data["sample"][0]["customer_name"], "Ann")

    def test_missing_input(self):
        config = self.config(input={"path": "nope.csv"})
        with self.assertRaises(ReaderError):
            run_pipeline(config)
        self.assertFalse((self.tmp / "out" / "orders.jsonl").exists())

    def test_describe(self):
        text = describe(self.config())
        self.assertIn("dedup keys=['order_id'] keep=last", text)
        self.assertTrue(text.endswith("orders.jsonl"))
