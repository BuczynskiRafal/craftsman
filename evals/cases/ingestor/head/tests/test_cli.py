import io
import json

from ingestor.cli import main

from .helpers import TempDirTestCase


class CliTest(TempDirTestCase):
    def call(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), out=out, err=err)
        return code, out.getvalue(), err.getvalue()

    def test_run(self):
        self.write_csv("in.csv", ["id", "name"], [["1", " Ann "], ["2", "Bo"]])
        config = self.write_json("p.json", {
            "input": {"path": "in.csv"},
            "transforms": [{"op": "strip", "fields": ["name"]}],
            "output": {"path": "out.jsonl"},
        })
        code, out, _ = self.call("run", str(config), "--report", str(self.tmp / "r.json"))
        self.assertEqual(code, 0)
        self.assertIn("written:    2", out)
        self.assertEqual(self.read_jsonl(self.tmp / "out.jsonl")[0]["name"], "Ann")
        self.assertTrue((self.tmp / "r.json").exists())

    def test_run_explain(self):
        config = self.write_json("p.json", {"input": {"path": "in.csv"}, "output": {"path": "out.jsonl"}})
        code, out, _ = self.call("run", str(config), "--explain")
        self.assertEqual(code, 0)
        self.assertIn("read ", out)
        self.assertFalse((self.tmp / "out.jsonl").exists())

    def test_run_with_checkpoint_and_resume(self):
        self.write_csv("in.csv", ["id"], [[str(i)] for i in range(6)])
        config = self.write_json("p.json", {
            "input": {"path": "in.csv"},
            "output": {"path": "out.jsonl"},
            "checkpoint": {"path": "p.checkpoint"},
        })
        code, out, _ = self.call("run", str(config), "--checkpoint-every", "2", "--resume")
        self.assertEqual(code, 0)
        self.assertIn("written:    6", out)
        self.assertNotIn("resumed at", out)
        self.assertFalse((self.tmp / "p.checkpoint").exists())

    def test_checkpoint_every_needs_section(self):
        config = self.write_json("p.json", {"input": {"path": "in.csv"}, "output": {"path": "out.jsonl"}})
        code, _, err = self.call("run", str(config), "--checkpoint-every", "5")
        self.assertEqual(code, 2)
        self.assertIn("checkpoint", err)

    def test_run_no_stages(self):
        self.write_csv("in.csv", ["id"], [["1"]])
        config = self.write_json("p.json", {"input": {"path": "in.csv"}, "output": {"path": "out.jsonl"}})
        code, out, _ = self.call("run", str(config))
        self.assertIn("stages:", out)
        code, out, _ = self.call("run", str(config), "--no-stages")
        self.assertEqual(code, 0)
        self.assertNotIn("stages:", out)

    def test_checkpoint_command(self):
        config = self.write_json("p.json", {
            "input": {"path": "in.csv"},
            "output": {"path": "out.jsonl"},
            "checkpoint": {"path": "p.checkpoint"},
        })
        code, out, _ = self.call("checkpoint", str(config))
        self.assertEqual((code, out.strip()), (0, "no checkpoint"))
        self.write_json("p.checkpoint", {"version": 1, "input_path": "in.csv", "offset": 7, "written": 5,
                                         "rejected": 2, "output_bytes": 40})
        code, out, _ = self.call("checkpoint", str(config))
        self.assertIn("offset 7, 5 written, 2 rejected", out)
        code, out, _ = self.call("checkpoint", str(config), "--clear")
        self.assertEqual(code, 0)
        self.assertFalse((self.tmp / "p.checkpoint").exists())

    def test_checkpoint_command_without_section(self):
        config = self.write_json("p.json", {"input": {"path": "in.csv"}, "output": {"path": "out.jsonl"}})
        code, _, err = self.call("checkpoint", str(config))
        self.assertEqual(code, 2)

    def test_run_missing_config(self):
        code, _, err = self.call("run", str(self.tmp / "nope.json"))
        self.assertEqual(code, 2)
        self.assertIn("ingestor: error:", err)

    def test_validate(self):
        data = self.write_csv("in.csv", ["id"], [["1"], ["x"]])
        schema = self.write_json("s.json", {"fields": [{"name": "id", "type": "int"}]})
        rejects = self.tmp / "rej.jsonl"
        code, out, _ = self.call("validate", str(data), "--schema", str(schema), "--rejects", str(rejects))
        self.assertEqual(code, 1)
        self.assertIn("1 valid, 1 invalid", out)
        self.assertEqual(len(self.read_jsonl(rejects)), 1)

    def test_profile(self):
        data = self.write_csv("in.csv", ["id", "v"], [["1", "a"], ["2", ""]])
        code, out, _ = self.call("profile", str(data), "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["records"], 2)

    def test_merge(self):
        snap = self.write_jsonl("s.jsonl", [{"id": 1}])
        delta = self.write_jsonl("d.jsonl", [{"id": 2}])
        code, out, _ = self.call("merge", str(snap), str(delta), "--key", "id", "--out", str(self.tmp / "m.jsonl"))
        self.assertEqual(code, 0)
        self.assertIn("2 records written", out)

    def test_jobs_exit_code(self):
        self.write_json("a.json", {"input": {"path": "missing.csv"}, "output": {"path": "o.jsonl"}})
        jobs = self.write_json("jobs.json", {"jobs": [{"name": "a", "config": "a.json"}]})
        code, out, _ = self.call("jobs", str(jobs))
        self.assertEqual(code, 2)
        self.assertIn("a: failed", out)

    def test_transforms_list(self):
        code, out, _ = self.call("transforms")
        self.assertEqual(code, 0)
        self.assertIn("fill_default", out)
