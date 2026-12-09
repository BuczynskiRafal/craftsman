import datetime as dt
import json
import unittest

from ingestor.report import RunReport

from .helpers import TempDirTestCase


class RunReportTest(unittest.TestCase):
    def test_dropped(self):
        self.assertEqual(RunReport(records_in=10, records_out=7).records_dropped, 3)

    def test_to_dict_is_json_ready(self):
        report = RunReport(records_in=1, records_out=1, sample=[{"d": dt.date(2024, 1, 1)}])
        data = report.to_dict()
        self.assertEqual(data["sample"], [{"d": "2024-01-01"}])
        self.assertEqual(data["records_dropped"], 0)
        json.dumps(data)

    def test_format_text_with_stages(self):
        report = RunReport(records_in=2, resumed_from=40, stages=[
            {"name": "read", "records_out": 2, "elapsed_ms": 1.0, "errors": 0, "last_error": ""},
            {"name": "1:strip", "records_out": 2, "elapsed_ms": 1.5, "errors": 0, "last_error": ""},
        ])
        text = report.format_text()
        self.assertIn("resumed at: record 40", text)
        self.assertIn("  1:strip         2 out        1.5 ms", text)

    def test_format_text(self):
        text = RunReport(input_path="in.csv", records_in=3, records_out=2, duration_ms=12.345).format_text()
        self.assertIn("read:       3", text)
        self.assertIn("12.3 ms", text)
        self.assertNotIn("enriched", text)


class WriteJsonTest(TempDirTestCase):
    def test_write(self):
        path = self.tmp / "r.json"
        RunReport(records_in=2).write_json(path)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["records_in"], 2)


if __name__ == "__main__":
    unittest.main()
