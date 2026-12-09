import datetime as dt
import decimal
import os
import unittest
from unittest import mock

from ingestor.errors import ConfigError, WriterError
from ingestor.writers import cell, detect_output_format, resolve_columns, write_csv, write_jsonl, write_records

from .helpers import TempDirTestCase


class CellTest(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(cell(None), "")
        self.assertEqual(cell(True), "true")
        self.assertEqual(cell(dt.date(2024, 1, 2)), "2024-01-02")
        self.assertEqual(cell(decimal.Decimal("1E+2")), "100")
        self.assertEqual(cell({"b": 1, "a": 2}), '{"a": 2, "b": 1}')
        self.assertEqual(cell(0), "0")


class ColumnsTest(unittest.TestCase):
    def test_modes(self):
        records = [{"a": 1}, {"b": 2, "a": 3}]
        self.assertEqual(resolve_columns(records, None), ["a"])
        self.assertEqual(resolve_columns(records, "first"), ["a"])
        self.assertEqual(resolve_columns(records, "union"), ["a", "b"])
        self.assertEqual(resolve_columns(records, ["b"]), ["b"])
        self.assertEqual(resolve_columns([], "union"), [])
        with self.assertRaises(ConfigError):
            resolve_columns(records, "all")


class FormatTest(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(detect_output_format("x.csv"), "csv")
        self.assertEqual(detect_output_format("x.jsonl"), "jsonl")
        self.assertEqual(detect_output_format("x.out", "csv"), "csv")
        with self.assertRaises(ConfigError):
            detect_output_format("x.out")


class CsvWriterTest(TempDirTestCase):
    def test_writes_header_and_rows(self):
        path = self.tmp / "out" / "a.csv"
        count = write_csv(path, [{"id": 1, "ok": True}, {"id": 2, "ok": None, "extra": "x"}])
        self.assertEqual(count, 2)
        self.assertEqual(path.read_text(encoding="utf-8"), "id,ok\n1,true\n2,\n")

    def test_union_columns(self):
        path = self.tmp / "a.csv"
        write_csv(path, [{"a": 1}, {"b": 2}], columns="union")
        self.assertEqual(self.read_csv(path), [{"a": "1", "b": ""}, {"a": "", "b": "2"}])

    def test_empty_input_writes_empty_file(self):
        path = self.tmp / "a.csv"
        self.assertEqual(write_csv(path, []), 0)
        self.assertEqual(path.read_text(encoding="utf-8"), "")

    def test_failed_write_leaves_no_file(self):
        path = self.tmp / "a.csv"
        with mock.patch("ingestor.writers.csv_writer.cell", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                write_csv(path, [{"a": 1}])
        self.assertFalse(path.exists())
        self.assertEqual(os.listdir(self.tmp), [])


class JsonlWriterTest(TempDirTestCase):
    def test_writes_lines(self):
        path = self.tmp / "a.jsonl"
        count = write_jsonl(path, [{"d": dt.date(2024, 1, 2), "n": decimal.Decimal("1.5")}, {"x": "é"}])
        self.assertEqual(count, 2)
        self.assertEqual(path.read_text(encoding="utf-8"), '{"d": "2024-01-02", "n": "1.5"}\n{"x": "é"}\n')

    def test_write_records_dispatch(self):
        self.assertEqual(write_records(self.tmp / "a.jsonl", [{"a": 1}]), 1)
        self.assertEqual(write_records(self.tmp / "a.csv", [{"a": 1}]), 1)
        self.assertEqual(self.read_csv(self.tmp / "a.csv"), [{"a": "1"}])

    def test_unwritable_directory(self):
        blocker = self.write_text("file", "x")
        with self.assertRaises((WriterError, OSError)):
            write_jsonl(blocker / "sub" / "a.jsonl", [{"a": 1}])


if __name__ == "__main__":
    unittest.main()
