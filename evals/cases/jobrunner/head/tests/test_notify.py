import io
import json
import threading

from jobrunner.clock import FakeClock
from jobrunner.hooks import HookManager
from jobrunner.notify import EventLog, ProgressPrinter
from jobrunner.result import JobResult
from jobrunner.status import Status
from tests.helpers import Calls, TempDirCase, job


class NotifyTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.job = job("build", Calls().ok())

    def test_progress_lines(self) -> None:
        out = io.StringIO()
        hooks = HookManager()
        ProgressPrinter(out).install(hooks)
        ok = JobResult("build", Status.SUCCEEDED, 1, 10.0, 11.25)
        bad = JobResult("build", Status.FAILED, 2, 10.0, 12.0, error="RuntimeError: x")
        hooks.fire("job_start", run_id="r", job=self.job, attempt=1)
        hooks.fire("job_retry", run_id="r", job=self.job, attempt=1, delay=2.0, error="TimeoutError")
        hooks.fire("job_success", run_id="r", job=self.job, result=ok)
        hooks.fire("job_failure", run_id="r", job=self.job, result=bad)
        self.assertEqual(
            out.getvalue().splitlines(),
            [
                "[retry] build attempt 1 failed, next in 2.0s: TimeoutError",
                "[ok]    build (1.2s)",
                "[FAIL]  build: RuntimeError: x",
            ],
        )

    def test_event_log(self) -> None:
        path = self.tmp / "logs" / "events.jsonl"
        hooks = HookManager()
        EventLog(path, FakeClock(0)).install(hooks)
        hooks.fire("run_start", run_id="r", jobs=["build"])
        hooks.fire("job_success", run_id="r", job=self.job, result=JobResult("build", Status.SUCCEEDED, 1, 0.0, 0.5))
        hooks.fire("run_end", run_id="r", results=[1, 2])
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([r["event"] for r in records], ["run_start", "job_success", "run_end"])
        self.assertEqual(records[1]["job"], "build")
        self.assertEqual(records[1]["duration"], 0.5)
        self.assertEqual(records[2]["jobs"], 2)
        self.assertEqual(records[0]["at"], "1970-01-01T00:00:00Z")

    def test_lines_stay_whole_with_many_threads(self) -> None:
        out = io.StringIO()
        printer = ProgressPrinter(out)
        path = self.tmp / "events.jsonl"
        log = EventLog(path, FakeClock(0))
        hooks = HookManager()
        printer.install(hooks)
        log.install(hooks)
        result = JobResult("build", Status.SUCCEEDED, 1, 0.0, 1.0, worker="jobrunner_1")

        def fire() -> None:
            for _ in range(30):
                hooks.fire("job_success", run_id="r", job=self.job, result=result)

        threads = [threading.Thread(target=fire) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(out.getvalue().splitlines(), ["[ok]    build (1.0s)"] * 120)
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(records), 120)
        self.assertEqual(records[0]["worker"], "jobrunner_1")
