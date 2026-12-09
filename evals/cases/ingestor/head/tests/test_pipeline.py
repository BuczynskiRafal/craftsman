import json
from unittest import mock

from ingestor import checkpoint as ckpt
from ingestor.config import config_from_dict
from ingestor.errors import ConfigError, ReaderError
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
        report = run_pipeline(self.config(), clock=FakeClock())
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
        self.assertEqual(report.duration_ms, 0.0)
        rejects = self.read_jsonl(self.tmp / "out" / "rejects.jsonl")
        self.assertEqual([r["index"] for r in rejects], [1])

    def test_stage_statistics(self):
        report = run_pipeline(self.config(), clock=FakeClock(step=0.001))
        stages = {s["name"]: s["records_out"] for s in report.stages}
        self.assertEqual(list(stages), ["read", "validate", "1:strip", "2:lower", "3:filter", "dedup", "enrich"])
        self.assertEqual(stages["read"], 5)
        self.assertEqual(stages["validate"], 4)
        self.assertEqual(stages["3:filter"], 3)
        self.assertEqual(stages["dedup"], 2)
        self.assertEqual(stages["enrich"], 2)
        self.assertGreater(report.duration_ms, 0)
        self.assertIn("stages:", report.format_text())

    def test_stages_can_be_left_out(self):
        report = run_pipeline(self.config(report={"stages": False}))
        self.assertEqual(report.stages, [])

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

    def test_failed_run_returns_report_with_error(self):
        config = self.config(on_invalid="fail", report={"path": "out/report.json"})
        report = run_pipeline(config)
        self.assertTrue(report.failed)
        self.assertIn("record 1", report.error)
        self.assertEqual([s["errors"] for s in report.stages][:2], [0, 1])
        self.assertFalse((self.tmp / "out" / "orders.jsonl").exists())
        data = json.loads((self.tmp / "out" / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(data["failed"])

    def test_missing_input(self):
        config = self.config(input={"path": "nope.csv"})
        with self.assertRaises(ReaderError):
            run_pipeline(config)
        self.assertFalse((self.tmp / "out" / "orders.jsonl").exists())

    def test_describe(self):
        text = describe(self.config())
        self.assertIn("dedup keys=['order_id'] keep=last", text)
        self.assertTrue(text.endswith("orders.jsonl"))

    def test_describe_checkpoint(self):
        text = describe(self.config(dedup=None, checkpoint={"path": "out/c.json", "every": 50}))
        self.assertIn("checkpoint every 50 records", text)


class CheckpointRunTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.write_csv("people.csv", ["id", "name"], [[str(i), f"name {i}"] for i in range(1, 11)])
        self.checkpoint = self.tmp / "out" / "people.checkpoint"

    def config(self, **overrides):
        data = {
            "input": {"path": "people.csv"},
            "output": {"path": "out/people.jsonl"},
            "checkpoint": {"path": "out/people.checkpoint", "every": 4},
        }
        data.update(overrides)
        return config_from_dict(data, self.tmp)

    def ids(self):
        return [r["id"] for r in self.read_jsonl(self.tmp / "out" / "people.jsonl")]

    def test_finished_run_removes_checkpoint(self):
        report = run_pipeline(self.config())
        self.assertEqual(report.records_out, 10)
        self.assertEqual(report.checkpoints, 2)
        self.assertEqual(self.ids(), [str(i) for i in range(1, 11)])
        self.assertFalse(self.checkpoint.exists())

    def test_checkpoint_is_saved_while_running(self):
        saved = []
        real_save = ckpt.save_checkpoint

        def spy(path, checkpoint):
            saved.append(checkpoint)
            real_save(path, checkpoint)

        with mock.patch("ingestor.pipeline.save_checkpoint", side_effect=spy):
            run_pipeline(self.config())
        self.assertEqual([c.written for c in saved], [4, 8])
        self.assertTrue(all(c.input_path == str(self.tmp / "people.csv") for c in saved))

    def test_interrupted_run_can_be_resumed(self):
        real_save = ckpt.save_checkpoint
        calls = []

        def save_then_crash(path, checkpoint):
            real_save(path, checkpoint)
            calls.append(checkpoint)
            if len(calls) == 2:
                raise RuntimeError("disk full")

        with mock.patch("ingestor.pipeline.save_checkpoint", side_effect=save_then_crash):
            with self.assertRaises(RuntimeError):
                run_pipeline(self.config())
        self.assertTrue(self.checkpoint.exists())
        self.assertEqual(len(self.ids()), 8)

        report = run_pipeline(self.config(), resume=True)
        ids = self.ids()
        self.assertGreater(report.resumed_from, 0)
        self.assertEqual(ids[:8], [str(i) for i in range(1, 9)])
        self.assertEqual(ids[-1], "10")
        self.assertEqual(len(ids), len(set(ids)))
        self.assertFalse(self.checkpoint.exists())

    def test_resume_without_checkpoint_starts_over(self):
        report = run_pipeline(self.config(), resume=True)
        self.assertEqual(report.resumed_from, 0)
        self.assertEqual(len(self.ids()), 10)

    def test_resume_needs_checkpoint_section(self):
        with self.assertRaises(ConfigError):
            run_pipeline(self.config(checkpoint=None), resume=True)

    def test_checkpoint_of_other_input_is_refused(self):
        ckpt.save_checkpoint(self.checkpoint, ckpt.Checkpoint("other.csv", 2, 2))
        with self.assertRaises(ConfigError):
            run_pipeline(self.config(), resume=True)

    def test_fresh_run_ignores_old_checkpoint(self):
        ckpt.save_checkpoint(self.checkpoint, ckpt.Checkpoint(str(self.tmp / "people.csv"), 6, 6))
        report = run_pipeline(self.config())
        self.assertEqual(report.resumed_from, 0)
        self.assertEqual(len(self.ids()), 10)

    def test_resume_appends_rejects(self):
        self.write_csv("people.csv", ["id", "name"], [["1", "a"], ["x", "b"], ["3", "c"], ["y", "d"], ["5", "e"]])
        config = self.config(
            schema={"fields": [{"name": "id", "type": "int"}]},
            rejects="out/rejects.jsonl",
            checkpoint={"path": "out/people.checkpoint", "every": 1},
        )
        report = run_pipeline(config)
        self.assertEqual(report.rejected, 2)
        rejects = self.read_jsonl(self.tmp / "out" / "rejects.jsonl")
        self.assertEqual([r["index"] for r in rejects], [1, 3])
