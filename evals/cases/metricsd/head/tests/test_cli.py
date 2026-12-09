import io
import json
import unittest

from metricsd import cli, persist
from metricsd.clock import ManualClock
from metricsd.timeutil import format_timestamp
from tests.helpers import MINUTE, SECOND, T0, TempDirTestCase, key

NOW = T0 + 10 * MINUTE
CPU_A = key("cpu", host="a")

SAMPLES = "\n".join(
    [f'cpu{{host="a"}} {0.1 * (i % 5):.1f} {T0 + (5 + i * 30) * SECOND}' for i in range(20)]
    + [f'cpu{{host="b"}} 0.9 {T0 + (5 + i * 30) * SECOND}' for i in range(20)]
    + [f"up 1 {T0 + 570 * SECOND}"]
)


class CliTestCase(TempDirTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.clock = ManualClock(NOW)
        self.data = self.path("data.json")

    def run_cli(self, *argv: str) -> tuple:
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(["--data", self.data, *argv], clock=self.clock, stdout=out, stderr=err, sleep=self.clock.advance)
        return code, out.getvalue(), err.getvalue()

    def ingest(self, text: str = SAMPLES, *extra: str) -> tuple:
        return self.run_cli("ingest", self.write("in.txt", text), *extra)


class IngestCommandTests(CliTestCase):
    def test_ingest_line_protocol(self) -> None:
        code, out, _ = self.ingest()
        self.assertEqual((code, out.strip()), (0, "accepted 41, rejected 0"))
        self.assertEqual(persist.load(self.data).point_count(), 41)

    def test_missing_timestamps_are_stamped_with_the_clock(self) -> None:
        self.ingest("up 1\n")
        self.assertEqual(persist.load(self.data).range(key("up")), [(NOW, 1.0)])

    def test_rejections_exit_1(self) -> None:
        code, out, err = self.ingest(f"cpu 1 {NOW}\nnot a sample\n", "--max-age", "1h")
        self.assertEqual(code, 1)
        self.assertIn("accepted 1, rejected 1", out)
        self.assertIn("rejected: line 2", err)

    def test_max_age(self) -> None:
        code, out, _ = self.ingest(SAMPLES, "--max-age", "5m")
        self.assertEqual(code, 1)
        self.assertIn("accepted 21, rejected 20", out)

    def test_jsonl_and_prom_round_trip(self) -> None:
        self.ingest()
        for fmt in ("jsonl", "prom"):
            with self.subTest(fmt=fmt):
                exported = self.path(f"export.{fmt}")
                self.assertEqual(self.run_cli("export", "--format", fmt, "--out", exported)[0], 0)
                other = self.path(f"other-{fmt}.json")
                out, err = io.StringIO(), io.StringIO()
                code = cli.main(["--data", other, "ingest", exported, "--format", fmt], clock=self.clock, stdout=out, stderr=err)
                self.assertEqual(code, 0, err.getvalue())
                self.assertEqual(persist.load(other).dump(), persist.load(self.data).dump())


class QueryCommandTests(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.ingest()

    def test_query(self) -> None:
        code, out, _ = self.run_cli("query", "max(cpu[10m])", "--end", str(NOW))
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ['cpu{host="a"} 0.4', 'cpu{host="b"} 0.9'])

    def test_several_queries(self) -> None:
        code, out, _ = self.run_cli("query", 'avg(cpu{host="b"}[5m])', "count(up[10m])", "--end", str(NOW))
        self.assertEqual(out.splitlines(), ['# avg(cpu{host="b"}[5m])', 'cpu{host="b"} 0.9', "# count(up[10m])", "up 1"])

    def test_relative_end(self) -> None:
        code, out, _ = self.run_cli("query", 'cpu{host="a"}', "--end", "now-5m")
        self.assertEqual(out.strip(), 'cpu{host="a"} 0.4')

    def test_json(self) -> None:
        code, out, _ = self.run_cli("query", "up", "--json", "--end", str(NOW))
        self.assertEqual(json.loads(out), [{"series": "up", "value": 1.0, "ts": T0 + 570 * SECOND, "points": 1}])

    def test_iso_end(self) -> None:
        code, out, _ = self.run_cli("query", 'cpu{host="a"}', "--end", "2023-11-14T22:05:00Z")
        self.assertEqual(out.strip(), 'cpu{host="a"} 0.4')

    def test_bad_query_exits_2(self) -> None:
        code, _, err = self.run_cli("query", "avg(cpu", "--end", str(NOW))
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("error: "))


class ExportCommandTests(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.ingest()

    def test_export_window_to_stdout(self) -> None:
        code, out, err = self.run_cli("export", "--name", "up", "--start", str(T0 + 500 * SECOND))
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["ts"], T0 + 570 * SECOND)
        self.assertIn("exported 1 lines", err)

    def test_export_rollups_as_jsonl(self) -> None:
        code, out, _ = self.run_cli("export", "--rollup", "5m", "--name", "cpu")
        rows = [json.loads(line) for line in out.splitlines()]
        self.assertEqual(len(rows), 4)
        self.assertEqual([r["ts"] for r in rows[:2]], [T0, T0 + 5 * MINUTE])
        self.assertEqual(rows[0]["count"], 10)
        self.assertEqual(rows[0]["width"], 5 * MINUTE)

    def test_export_rollups_as_text(self) -> None:
        code, out, err = self.run_cli("export", "--rollup", "5m", "--format", "prom", "--name", "cpu")
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertEqual(lines[0], "# TYPE cpu:avg_5m gauge")
        self.assertEqual(len(lines), 4 * 4 + 4)
        self.assertIn("exported 16 lines", err)

    def test_bad_rollup_width(self) -> None:
        code, _, err = self.run_cli("export", "--rollup", "0s")
        self.assertEqual(code, 2)
        self.assertIn("positive", err)


class RollupCommandTests(CliTestCase):
    def test_table(self) -> None:
        self.ingest()
        code, out, _ = self.run_cli("rollup", "--width", "5m", "--name", "cpu", "--stat", "max")
        lines = out.splitlines()
        self.assertEqual(lines[0].split(), ["series", "bucket", "count", "max"])
        self.assertIn(format_timestamp(T0), lines[1])
        self.assertTrue(lines[1].endswith("0.4"))
        self.assertEqual(len(lines), 5)


class DownsampleCommandTests(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.ingest()

    def test_downsample_old_points(self) -> None:
        code, out, _ = self.run_cli("downsample", "--older-than", "5m", "--width", "5m", "--name", "cpu")
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "replaced 20 points of 2 series by 2 (before 2023-11-14T22:05:00Z)")
        store = persist.load(self.data)
        self.assertEqual(store.range(CPU_A, None, T0 + 5 * MINUTE), [(T0, 0.2)])
        self.assertEqual(len(store.range(CPU_A, T0 + 5 * MINUTE)), 10)
        self.assertEqual(store.point_count(), 41 - 20 + 2)

    def test_dry_run_changes_nothing(self) -> None:
        code, out, _ = self.run_cli("downsample", "--older-than", "5m", "--width", "1m", "--agg", "max", "--dry-run")
        self.assertEqual(out.strip(), "would replace 20 points of 2 series by 10 (before 2023-11-14T22:05:00Z)")
        self.assertEqual(persist.load(self.data).point_count(), 41)

    def test_cutoff_inside_a_bucket_keeps_that_bucket(self) -> None:
        code, out, _ = self.run_cli("downsample", "--older-than", "7m", "--width", "5m")
        self.assertIn("replaced 0 points of 0 series", out)

    def test_width_must_be_positive(self) -> None:
        code, _, err = self.run_cli("downsample", "--older-than", "5m", "--width", "0s")
        self.assertEqual(code, 2)
        self.assertIn("positive", err)


class RetentionCommandTests(CliTestCase):
    def test_dry_run_then_apply(self) -> None:
        config = self.write("metricsd.json", json.dumps({"retention": {"raw": "5m", "rollups": "1d"}}))
        self.ingest()
        code, out, _ = self.run_cli("--config", config, "retention", "--dry-run")
        self.assertEqual(out.strip(), "would remove 20 points")
        code, out, _ = self.run_cli("--config", config, "retention")
        self.assertTrue(out.startswith("removed 20 points older than"))
        self.assertEqual(persist.load(self.data).point_count(), 21)


class AlertsCommandTests(CliTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.ingest()
        self.rules = self.write(
            "rules.json",
            json.dumps(
                [
                    {"name": "cpu_high", "expr": "avg(cpu[5m])", "op": ">", "threshold": 0.8},
                    {"name": "cpu_busy", "expr": "max(cpu[5m])", "op": ">", "threshold": 0.3, "for": "10m"},
                ]
            ),
        )

    def test_firing_and_pending(self) -> None:
        code, out, _ = self.run_cli("alerts", "--rules", self.rules, "--at", str(NOW))
        self.assertEqual(code, 1)
        self.assertEqual(
            out.splitlines(),
            ['FIRING cpu_high cpu{host="b"} 0.9', 'PENDING cpu_busy cpu{host="a"} 0.4', 'PENDING cpu_busy cpu{host="b"} 0.9'],
        )

    def test_silenced(self) -> None:
        silences = self.write("silences.json", json.dumps([{"matchers": '{host="b"}', "until": "2023-11-14T22:11:00Z"}]))
        code, out, _ = self.run_cli("alerts", "--rules", self.rules, "--silences", silences, "--at", str(NOW))
        self.assertEqual(code, 0)
        self.assertIn('FIRING cpu_high cpu{host="b"} 0.9 (silenced)', out)

    def test_without_rules(self) -> None:
        code, _, err = self.run_cli("alerts")
        self.assertEqual(code, 2)
        self.assertIn("no rules file", err)


class ReportAndRunTests(CliTestCase):
    def test_report(self) -> None:
        self.ingest()
        code, out, _ = self.run_cli("report", "--name", "up")
        self.assertEqual(code, 0)
        self.assertIn(format_timestamp(T0 + 570 * SECOND), out)
        self.assertIn(" 30s ", out)
        self.assertTrue(out.strip().endswith("1 series, 1 points"))

    def test_run_saves_the_data_file(self) -> None:
        config = self.write("metricsd.json", json.dumps({"save_every": "15s"}))
        self.ingest()
        code, _, _ = self.run_cli("--config", config, "run", "--ticks", "2")
        self.assertEqual(code, 0)
        with open(self.data, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["saved_at"], NOW + 15 * SECOND)
        self.assertEqual(persist.load(self.data).point_count(), 41)

    def test_bad_config_exits_2(self) -> None:
        config = self.write("bad.json", json.dumps({"tick": "never"}))
        code, _, err = self.run_cli("--config", config, "report")
        self.assertEqual(code, 2)
        self.assertIn("tick", err)


if __name__ == "__main__":
    unittest.main()
