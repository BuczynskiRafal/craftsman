import gzip
import unittest

from ingestor.errors import ConfigError, ReaderError
from ingestor.readers import RecordSource, ReaderOptions, detect_format, read_csv, read_jsonl, read_records

from .helpers import TempDirTestCase


class DetectFormatTest(unittest.TestCase):
    def test_by_extension(self):
        self.assertEqual(detect_format("a.csv"), "csv")
        self.assertEqual(detect_format("a.TSV"), "csv")
        self.assertEqual(detect_format("a.jsonl.gz"), "jsonl")
        self.assertEqual(detect_format("a.ndjson"), "jsonl")

    def test_explicit_wins(self):
        self.assertEqual(detect_format("a.csv", "jsonl"), "jsonl")
        with self.assertRaises(ConfigError):
            detect_format("a.csv", "xml")

    def test_unknown(self):
        with self.assertRaises(ConfigError):
            detect_format("a.parquet")


class OptionsTest(unittest.TestCase):
    def test_validation(self):
        with self.assertRaises(ConfigError):
            ReaderOptions(on_error="ignore")
        with self.assertRaises(ConfigError):
            ReaderOptions(delimiter=";;")


class CsvReaderTest(TempDirTestCase):
    def test_reads_rows_as_strings(self):
        path = self.write_text("a.csv", "id, name\n1,Ann\n2,\"Bo, Jr\"\n")
        self.assertEqual(read_csv(path), [{"id": "1", "name": "Ann"}, {"id": "2", "name": "Bo, Jr"}])

    def test_empty_file(self):
        self.assertEqual(read_csv(self.write_text("e.csv", "")), [])

    def test_blank_lines_are_ignored(self):
        path = self.write_text("a.csv", "id\n1\n\n2\n")
        self.assertEqual([r["id"] for r in read_csv(path)], ["1", "2"])

    def test_quoted_newline(self):
        path = self.write_text("a.csv", 'id,text\n1,"two\nlines"\n2,x\n')
        records = read_csv(path)
        self.assertEqual(records[0]["text"], "two\nlines")
        self.assertEqual(len(records), 2)

    def test_wrong_cell_count_fails_with_line(self):
        path = self.write_text("a.csv", "id,name\n1,Ann\n2\n")
        with self.assertRaises(ReaderError) as ctx:
            read_csv(path)
        self.assertEqual(ctx.exception.line, 3)
        self.assertIn("a.csv:3:", str(ctx.exception))

    def test_wrong_cell_count_skipped(self):
        path = self.write_text("a.csv", "id,name\n1,Ann\n2\n3,Cy\n")
        with self.assertLogs("ingestor.readers.csv_reader", "WARNING"):
            records = read_csv(path, ReaderOptions(on_error="skip"))
        self.assertEqual([r["id"] for r in records], ["1", "3"])

    def test_duplicate_header(self):
        with self.assertRaises(ReaderError):
            read_csv(self.write_text("a.csv", "id,id\n1,2\n"))

    def test_tsv_delimiter(self):
        path = self.write_text("a.tsv", "id\tname\n1\tAnn\n")
        self.assertEqual(read_csv(path), [{"id": "1", "name": "Ann"}])

    def test_missing_file(self):
        with self.assertRaises(ReaderError):
            read_csv(self.tmp / "missing.csv")

    def test_gzip(self):
        path = self.tmp / "a.csv.gz"
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write("id\n1\n")
        self.assertEqual(list(read_records(path)), [{"id": "1"}])


class JsonlReaderTest(TempDirTestCase):
    def test_reads_objects(self):
        path = self.write_text("a.jsonl", '{"id": 1}\n\n{"id": 2, "tags": ["x"]}\n')
        self.assertEqual(read_jsonl(path), [{"id": 1}, {"id": 2, "tags": ["x"]}])

    def test_bad_line_fails(self):
        path = self.write_text("a.jsonl", '{"id": 1}\n{"id": \n')
        with self.assertRaises(ReaderError) as ctx:
            read_jsonl(path)
        self.assertEqual(ctx.exception.line, 2)

    def test_non_object_fails(self):
        with self.assertRaises(ReaderError):
            read_jsonl(self.write_text("a.jsonl", "[1, 2]\n"))

    def test_bad_line_skipped(self):
        path = self.write_text("a.jsonl", '{"id": 1}\nnope\n{"id": 3}\n')
        with self.assertLogs("ingestor.readers.jsonl_reader", "WARNING"):
            records = read_jsonl(path, ReaderOptions(on_error="skip"))
        self.assertEqual([r["id"] for r in records], [1, 3])

    def test_read_records_dispatches(self):
        path = self.write_jsonl("x.ndjson", [{"a": 1}])
        self.assertEqual(list(read_records(path)), [{"a": 1}])


class ReadRecordsStreamingTest(TempDirTestCase):
    def test_is_lazy(self):
        path = self.write_text("a.jsonl", '{"id": 1}\nnope\n')
        stream = read_records(path)
        self.assertEqual(next(stream), {"id": 1})
        with self.assertRaises(ReaderError):
            next(stream)

    def test_missing_file_raises_immediately(self):
        with self.assertRaises(ReaderError):
            read_records(self.tmp / "missing.jsonl")


class RecordSourceTest(TempDirTestCase):
    def test_csv_position_follows_reader(self):
        path = self.write_text("a.csv", "id\n1\n\n2\n")
        with RecordSource(path) as source:
            self.assertEqual(source.position, 0)
            records = iter(source)
            next(records)
            self.assertEqual(source.position, 2)
            next(records)
            self.assertEqual(source.position, 4)

    def test_jsonl_position(self):
        path = self.write_text("a.jsonl", '{"id": 1}\n\n{"id": 2}\n')
        with RecordSource(path) as source:
            self.assertEqual([r["id"] for r in source], [1, 2])
            self.assertEqual(source.position, 3)

    def test_skip(self):
        path = self.write_csv("a.csv", ["id"], [[str(i)] for i in range(5)])
        with RecordSource(path) as source:
            self.assertEqual(source.skip(2), 2)
            self.assertEqual([r["id"] for r in source], ["2", "3", "4"])

    def test_skip_past_end(self):
        path = self.write_jsonl("a.jsonl", [{"id": 1}])
        with RecordSource(path) as source:
            self.assertEqual(source.skip(5), 1)
            self.assertEqual(list(source), [])

    def test_format_and_close(self):
        path = self.write_jsonl("a.data", [{"id": 1}])
        source = RecordSource(path, "jsonl")
        self.assertEqual(source.format, "jsonl")
        source.close()


if __name__ == "__main__":
    unittest.main()
