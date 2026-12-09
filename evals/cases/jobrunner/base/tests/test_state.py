import json

from jobrunner.errors import StateFileError
from jobrunner.result import JobResult
from jobrunner.state import StateFile
from jobrunner.status import Status
from tests.helpers import TempDirCase


class StateTests(TempDirCase):
    def test_missing_file_is_empty(self) -> None:
        state = StateFile.load(self.tmp / "state.json")
        self.assertTrue(state.is_empty())
        self.assertIs(state.status("x"), Status.PENDING)

    def test_round_trip(self) -> None:
        path = self.tmp / "s" / "state.json"
        state = StateFile.load(path)
        state.begin_run("run-1")
        state.set_result(JobResult("build", Status.SUCCEEDED, 2, 1.0, 3.0))
        state.set_result(JobResult("test", Status.FAILED, 1, 3.0, 4.0, error="E: x"))
        state.save()
        loaded = StateFile.load(path)
        self.assertEqual(loaded.last_run, "run-1")
        self.assertIs(loaded.status("build"), Status.SUCCEEDED)
        self.assertEqual(loaded.entry("build")["attempts"], 2)
        self.assertEqual(loaded.entry("test")["error"], "E: x")
        self.assertEqual(loaded.entry("test")["run_id"], "run-1")
        self.assertEqual(loaded.succeeded(), {"build"})
        self.assertEqual(loaded.names(), ["build", "test"])

    def test_entry_is_a_copy(self) -> None:
        state = StateFile(self.tmp / "x.json")
        state.set_result(JobResult("a", Status.SUCCEEDED, 1, 0.0, 1.0))
        state.entry("a")["status"] = "failed"
        self.assertIs(state.status("a"), Status.SUCCEEDED)

    def test_reset(self) -> None:
        state = StateFile(self.tmp / "x.json")
        for name in ("a", "b"):
            state.set_result(JobResult(name, Status.SUCCEEDED, 1, 0.0, 1.0))
        self.assertEqual(state.reset(["a", "zz"]), ["a"])
        self.assertEqual(state.names(), ["b"])
        self.assertEqual(state.reset(), ["b"])

    def test_corrupt_and_foreign_files(self) -> None:
        bad = self.tmp / "bad.json"
        bad.write_text("{not json", encoding="utf-8")
        with self.assertRaises(StateFileError):
            StateFile.load(bad)
        for data in ({"version": 99, "jobs": {}}, [], {"version": 1, "jobs": {"a": {"status": "weird"}}}):
            path = self.write_json("other.json", data)
            with self.subTest(data=data), self.assertRaises(StateFileError):
                StateFile.load(path)

    def test_saved_file_is_sorted_json(self) -> None:
        path = self.tmp / "state.json"
        state = StateFile(path)
        state.set_result(JobResult("b", Status.SUCCEEDED, 1, 0.0, 1.0))
        state.set_result(JobResult("a", Status.SKIPPED, 0, 1.0, 1.0, error="dep"))
        state.save()
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(list(data["jobs"]), ["a", "b"])
        self.assertEqual(data["version"], 1)
