from jobrunner.errors import StoreError
from jobrunner.result import JobResult
from jobrunner.status import Status
from jobrunner.store import ResultStore
from tests.helpers import TempDirCase


class StoreTests(TempDirCase):
    def setUp(self) -> None:
        super().setUp()
        self.store = ResultStore(self.tmp / "runs")

    def results(self, status: Status = Status.SUCCEEDED) -> list[JobResult]:
        return [JobResult("a", Status.SUCCEEDED, 1, 0.0, 1.0, output={"n": 1}), JobResult("b", status, 1, 1.0, 2.0)]

    def test_save_and_load(self) -> None:
        self.store.save_run("20240101T000000-aaaa", self.results(), {"total": 2}, {"counters": {}})
        record = self.store.load_run("20240101T000000-aaaa")
        self.assertEqual([r.name for r in record.results], ["a", "b"])
        self.assertEqual(record.results[0].output, {"n": 1})
        self.assertEqual(record.summary, {"total": 2})
        self.assertEqual(record.result("b").status, Status.SUCCEEDED)
        self.assertIsNone(record.result("zz"))

    def test_latest_and_prune(self) -> None:
        self.assertIsNone(self.store.latest())
        for run_id in ("20240103T000000-cccc", "20240101T000000-aaaa", "20240102T000000-bbbb"):
            self.store.save_run(run_id, self.results())
        self.assertEqual(self.store.latest().run_id, "20240103T000000-cccc")
        self.assertEqual(self.store.prune(2), ["20240101T000000-aaaa"])
        self.assertEqual(self.store.run_ids(), ["20240102T000000-bbbb", "20240103T000000-cccc"])
        with self.assertRaises(ValueError):
            self.store.prune(-1)

    def test_bad_ids_and_records(self) -> None:
        for run_id in ("", "../x", ".hidden", "a/b"):
            with self.subTest(run_id=run_id), self.assertRaises(StoreError):
                self.store.load_run(run_id)
        with self.assertRaises(StoreError):
            self.store.load_run("missing")
        (self.tmp / "runs").mkdir(exist_ok=True)
        (self.tmp / "runs" / "broken.json").write_text('{"results": [{"status": "ok"}]}', encoding="utf-8")
        with self.assertRaises(StoreError):
            self.store.load_run("broken")
