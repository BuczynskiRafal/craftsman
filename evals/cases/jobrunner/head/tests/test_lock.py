import json

from jobrunner.clock import FakeClock
from jobrunner.errors import LockedError
from jobrunner.lock import RunLock
from tests.helpers import TempDirCase


class LockTests(TempDirCase):
    def test_exclusive(self) -> None:
        clock = FakeClock()
        path = self.tmp / "run.lock"
        with RunLock(path, clock):
            self.assertTrue(path.exists())
            with self.assertRaises(LockedError):
                RunLock(path, clock).acquire()
        self.assertFalse(path.exists())

    def test_stale_lock_is_taken_over(self) -> None:
        clock = FakeClock(1000.0)
        path = self.tmp / "run.lock"
        path.write_text(json.dumps({"pid": 1, "at": 0.0}), encoding="utf-8")
        lock = RunLock(path, clock, stale_after=500)
        lock.acquire()
        self.assertEqual(lock.info()["at"], 1000.0)
        lock.release()

    def test_unreadable_lock_is_stale(self) -> None:
        path = self.tmp / "run.lock"
        path.write_text("garbage", encoding="utf-8")
        with RunLock(path, FakeClock()) as lock:
            self.assertTrue(lock.held)

    def test_release_is_idempotent_and_double_acquire_fails(self) -> None:
        lock = RunLock(self.tmp / "run.lock", FakeClock())
        lock.acquire()
        with self.assertRaises(RuntimeError):
            lock.acquire()
        lock.release()
        lock.release()
        self.assertFalse(lock.held)
