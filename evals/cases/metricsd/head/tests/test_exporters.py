import io
import json
import unittest

from metricsd.errors import ParseError, ValidationError
from metricsd.exporters import get_exporter, jsonl, promtext
from metricsd.rollup import compute_rollup
from tests.helpers import MINUTE, SECOND, T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")
UP = key("up")


def sample_store():
    return make_store(
        {
            CPU_A: [(T0, 0.5), (T0 + 15 * SECOND, 0.75)],
            CPU_B: [(T0 + 5 * SECOND, 0.25)],
            UP: [(T0, 1.0)],
        }
    )


class JsonlTests(unittest.TestCase):
    def test_export_points(self) -> None:
        out = io.StringIO()
        count = jsonl.export_points(sample_store(), out)
        lines = out.getvalue().splitlines()
        self.assertEqual(count, 4)
        self.assertEqual(json.loads(lines[0]), {"name": "cpu", "labels": {"host": "a"}, "ts": T0, "value": 0.5})
        self.assertEqual(lines[0], '{"labels":{"host":"a"},"name":"cpu","ts":%d,"value":0.5}' % T0)

    def test_window_and_keys(self) -> None:
        out = io.StringIO()
        self.assertEqual(jsonl.export_points(sample_store(), out, [CPU_A], T0 + 1, None), 1)

    def test_reads_files_written_in_seconds(self) -> None:
        line = '{"labels":{},"name":"up","ts":1699999200.5,"value":1.0}'
        self.assertEqual(next(jsonl.read_points([line])).ts, T0 + 500)

    def test_round_trip(self) -> None:
        out = io.StringIO()
        jsonl.export_points(sample_store(), out)
        samples = list(jsonl.read_points(out.getvalue().splitlines()))
        self.assertEqual([(s.name, s.labels, s.ts, s.value) for s in samples][0], ("cpu", {"host": "a"}, T0, 0.5))
        self.assertEqual(len(samples), 4)

    def test_read_errors(self) -> None:
        with self.assertRaisesRegex(ParseError, "line 2"):
            list(jsonl.read_points(['{"name":"a","value":1}', '{"name":"a"}']))

    def test_export_rollups(self) -> None:
        rows = compute_rollup([(T0 + 10 * SECOND, 1.0), (T0 + 20 * SECOND, 3.0)], 5 * MINUTE)
        out = io.StringIO()
        self.assertEqual(jsonl.export_rollups({CPU_A: rows}, out), 1)
        obj = json.loads(out.getvalue())
        self.assertEqual(obj["ts"], T0)
        self.assertEqual((obj["count"], obj["sum"], obj["min"], obj["max"], obj["last"]), (2, 4.0, 1.0, 3.0, 3.0))
        self.assertEqual(obj["width"], 5 * MINUTE)


class PromTextTests(unittest.TestCase):
    def test_export_points(self) -> None:
        out = io.StringIO()
        count = promtext.export_points(sample_store(), out)
        self.assertEqual(count, 4)
        self.assertEqual(
            out.getvalue().splitlines(),
            [
                "# TYPE cpu gauge",
                f'cpu{{host="a"}} 0.5 {T0}',
                f'cpu{{host="a"}} 0.75 {T0 + 15000}',
                f'cpu{{host="b"}} 0.25 {T0 + 5000}',
                "# TYPE up gauge",
                f"up 1.0 {T0}",
            ],
        )

    def test_without_timestamps(self) -> None:
        out = io.StringIO()
        promtext.export_points(sample_store(), out, [UP], timestamps=False)
        self.assertEqual(out.getvalue(), "# TYPE up gauge\nup 1.0\n")

    def test_round_trip(self) -> None:
        out = io.StringIO()
        promtext.export_points(sample_store(), out)
        samples = list(promtext.read_text(out.getvalue().splitlines()))
        self.assertEqual(len(samples), 4)
        self.assertEqual((samples[1].name, samples[1].ts, samples[1].value), ("cpu", T0 + 15 * SECOND, 0.75))

    def test_export_rollups(self) -> None:
        rows = compute_rollup([(T0 + 10 * SECOND, 1.0), (T0 + 20 * SECOND, 3.0), (T0 + 310 * SECOND, 4.0)], 5 * MINUTE)
        out = io.StringIO()
        self.assertEqual(promtext.export_rollups({CPU_A: rows, CPU_B: rows[:1]}, out), 12)
        lines = out.getvalue().splitlines()
        self.assertEqual(lines[0], "# TYPE cpu:avg_5m gauge")
        self.assertTrue(lines[1].startswith('cpu:avg_5m{host="a"} 2.0 '))
        self.assertTrue(lines[2].startswith('cpu:avg_5m{host="a"} 4.0 '))
        self.assertTrue(lines[3].startswith('cpu:avg_5m{host="b"} 2.0 '))
        self.assertIn("# TYPE cpu:count_5m gauge", lines)
        self.assertEqual(sum(1 for line in lines if line.startswith("# TYPE")), 4)

    def test_rollups_can_be_read_back(self) -> None:
        rows = compute_rollup([(T0 + 10 * SECOND, 1.0), (T0 + 20 * SECOND, 3.0)], 5 * MINUTE)
        out = io.StringIO()
        promtext.export_rollups({CPU_A: rows}, out)
        samples = list(promtext.read_text(out.getvalue().splitlines()))
        self.assertEqual(sorted(s.name for s in samples), ["cpu:avg_5m", "cpu:count_5m", "cpu:max_5m", "cpu:min_5m"])
        self.assertTrue(all(s.labels == {"host": "a"} for s in samples))


class RegistryTests(unittest.TestCase):
    def test_get(self) -> None:
        self.assertIs(get_exporter("jsonl"), jsonl)
        self.assertIs(get_exporter("prom"), promtext)
        with self.assertRaises(ValidationError):
            get_exporter("csv")


if __name__ == "__main__":
    unittest.main()
