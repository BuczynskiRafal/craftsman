from ingestor.jobs import load_jobs, run_jobs, summary
from ingestor.errors import ConfigError

from .helpers import TempDirTestCase


class JobsTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.write_csv("incoming/a.csv", ["id"], [["1"], ["2"]])
        self.write_json("a.json", {"input": {"path": "incoming/a.csv"}, "output": {"path": "out/a.jsonl"}})
        self.write_json("b.json", {"input": {"path": "incoming/b.csv"}, "output": {"path": "out/b.jsonl"}})

    def test_success_archives_and_failure_keeps_going(self):
        jobs_path = self.write_json("jobs.json", {"archive": "processed", "jobs": [
            {"name": "b", "config": "b.json"},
            {"name": "a", "config": "a.json"},
        ]})
        results = run_jobs(load_jobs(jobs_path))
        self.assertEqual([(r.name, r.status) for r in results], [("b", "failed"), ("a", "ok")])
        self.assertEqual(results[1].records_out, 2)
        self.assertTrue((self.tmp / "processed" / "a.csv").exists())
        self.assertFalse((self.tmp / "incoming" / "a.csv").exists())
        self.assertIn("1 ok, 1 failed", summary(results))

    def test_without_archive(self):
        jobs_path = self.write_json("jobs.json", {"jobs": [{"name": "a", "config": "a.json"}]})
        results = run_jobs(load_jobs(jobs_path))
        self.assertEqual(results[0].status, "ok")
        self.assertIsNone(results[0].archived_to)
        self.assertTrue((self.tmp / "incoming" / "a.csv").exists())

    def test_bad_jobs_file(self):
        for data in ({}, {"jobs": [{"name": "a"}]}, {"jobs": [{"name": "a", "config": "a.json"},
                                                               {"name": "a", "config": "b.json"}]}):
            with self.subTest(data=data), self.assertRaises(ConfigError):
                load_jobs(self.write_json("jobs.json", data))
