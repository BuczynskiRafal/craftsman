import contextlib
import io
import json

from jobrunner import cli
from jobrunner.clock import FakeClock
from jobrunner.lock import RunLock
from tests.helpers import TempDirCase

JOBS = {
    "jobs": [
        {"name": "one", "call": "tests.helpers:fn_number", "params": {"n": 1}, "tags": ["math"]},
        {"name": "two", "call": "tests.helpers:fn_number", "params": {"n": 2}},
        {"name": "total", "call": "tests.helpers:fn_sum_upstream", "deps": ["one", "two"], "params": {"add": 10},
         "description": "adds things up"},
    ]
}


class CliTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.clock = FakeClock()
        self.write_json("jobs.json", JOBS)

    def cli(self, *argv: str, env: dict | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(list(argv), out, err, env=env or {}, cwd=self.tmp, clock=self.clock)
        return code, out.getvalue(), err.getvalue()

    def test_list(self) -> None:
        code, out, _ = self.cli("list")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["one [math]", "two", "total <- one, two  - adds things up"])

    def test_run_and_output(self) -> None:
        code, out, _ = self.cli("run", "--output", "result.json")
        self.assertEqual(code, 0)
        self.assertIn("[ok]    total", out)
        self.assertIn("ok: 3 succeeded, 0 failed", out)
        self.assertEqual(out.splitlines()[-1], "3 job(s) on 3 worker(s)")
        self.assertEqual(json.loads((self.tmp / "result.json").read_text(encoding="utf-8")), 13)

    def test_run_json(self) -> None:
        code, out, _ = self.cli("run", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["summary"]["succeeded"], 3)
        self.assertEqual(data["metrics"]["counters"]["jobs.started"], 3)
        self.assertEqual(data["workers"], 3)

    def test_workers_option(self) -> None:
        code, out, _ = self.cli("run", "--json", "--workers", "2")
        self.assertEqual(json.loads(out)["workers"], 2)
        code, out, _ = self.cli("run", "--json", "-w", "1", env={"JOBRUNNER_WORKERS": "8"})
        self.assertEqual(json.loads(out)["workers"], 1)
        code, out, _ = self.cli("run", "--json", env={"JOBRUNNER_WORKERS": "2"})
        self.assertEqual(json.loads(out)["workers"], 2)
        for bad in ("-1", "many", "1000"):
            with self.subTest(bad=bad), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    self.cli("run", "--workers", bad)

    def test_status_of_an_unfinished_run(self) -> None:
        self.write_json(".jobrunner/state.json", {
            "version": 1, "last_run": "20240101T000000-abcd", "in_progress": True,
            "jobs": {"one": {"status": "succeeded", "attempts": 1}, "two": {"status": "failed", "attempts": 2}},
        })
        code, out, _ = self.cli("status")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[0], "run 20240101T000000-abcd is in progress or was interrupted")
        self.assertIn("!  two    failed", out)

    def test_interrupted_run_is_mentioned(self) -> None:
        self.write_json(".jobrunner/state.json", {
            "version": 1, "last_run": "x", "in_progress": True,
            "jobs": {"one": {"status": "succeeded", "attempts": 1}, "two": {"status": "running", "attempts": 1}},
        })
        code, out, _ = self.cli("run", "--resume")
        self.assertEqual(code, 0)
        self.assertIn("previous run was interrupted while running: two", out)
        self.assertIn("resumed, left out: one", out)

    def test_failed_run_exit_code(self) -> None:
        jobs = {"jobs": [{"name": "bad", "call": "tests.helpers:fn_fail"}, {"name": "after", "call": "tests.helpers:fn_ok", "deps": ["bad"]}]}
        self.write_json("jobs.json", jobs)
        code, out, _ = self.cli("run", "-q")
        self.assertEqual(code, 1)
        self.assertIn("RuntimeError: bad failed", out)
        self.assertNotIn("[FAIL]", out)

    def test_status_reset_and_history(self) -> None:
        self.assertEqual(self.cli("status")[1], "no runs yet\n")
        self.cli("run", "-q")
        self.clock.advance(60)
        self.cli("run", "-q")
        code, out, _ = self.cli("status")
        self.assertEqual(code, 0)
        self.assertIn("+  total  succeeded", out)
        code, out, _ = self.cli("history", "total", "--export", "hist.json")
        self.assertIn("2 run(s), success rate 100%", out)
        self.assertEqual(len(json.loads((self.tmp / "hist.json").read_text(encoding="utf-8"))), 2)
        self.assertEqual(self.cli("history", "--flaky")[1], "no flaky jobs\n")
        self.assertEqual(self.cli("reset", "one")[1], "forgot 1 job(s)\n")
        self.assertIn("   one    pending", self.cli("status")[1])

    def test_plan_and_resume(self) -> None:
        code, out, _ = self.cli("plan")
        self.assertEqual(out.splitlines()[0], "wave 1: one, two")
        self.cli("run", "-q", "one")
        code, out, _ = self.cli("plan", "--resume")
        self.assertEqual(out.splitlines()[0], "wave 1: two")

    def test_show(self) -> None:
        self.assertEqual(self.cli("show", "latest")[1], "no runs yet\n")
        self.cli("run", "-q")
        code, out, _ = self.cli("show", "latest")
        self.assertEqual(code, 0)
        self.assertIn("ok: 3 succeeded", out)
        self.assertEqual(self.cli("show", "nope")[0], 2)

    def test_errors_and_lock(self) -> None:
        code, _, err = self.cli("run", "missing-job")
        self.assertEqual(code, 2)
        self.assertIn("unknown job(s): missing-job", err)
        self.assertEqual(self.cli("-f", "nothing.json", "list")[0], 2)
        self.assertEqual(self.cli("history")[0], 2)
        with RunLock(self.tmp / ".jobrunner" / "run.lock", self.clock):
            self.assertEqual(self.cli("run")[0], 3)

    def test_env_and_event_log(self) -> None:
        self.write_json("jobrunner.json", {"event_log": "events.jsonl"})
        code, _, _ = self.cli("run", "-q", env={"JOBRUNNER_STATE": "custom-state.json"})
        self.assertEqual(code, 0)
        self.assertTrue((self.tmp / "custom-state.json").exists())
        events = (self.tmp / "events.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(json.loads(events[0])["event"], "run_start")
        self.assertEqual(json.loads(events[-1])["event"], "run_end")
