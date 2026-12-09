import json
import os

from deploykit.errors import LockError
from deploykit.locking import DeployLock

from .support import TargetFixture


class LockTests(TargetFixture):
    def path(self):
        return os.path.join(self.tmp, "t", ".deploy.lock")

    def test_exclusive(self):
        with DeployLock(self.path(), self.clock, owner="a"):
            with self.assertRaises(LockError) as ctx:
                DeployLock(self.path(), self.clock, owner="b").acquire()
            self.assertIn("locked by a", str(ctx.exception))
        self.assertFalse(os.path.exists(self.path()))

    def test_released_on_error(self):
        with self.assertRaises(RuntimeError):
            with DeployLock(self.path(), self.clock):
                raise RuntimeError("x")
        self.assertIsNone(DeployLock(self.path(), self.clock).holder())

    def test_stale_lock_is_broken(self):
        old = DeployLock(self.path(), self.clock, stale_after=60, owner="old").acquire()
        self.clock.advance(61)
        new = DeployLock(self.path(), self.clock, stale_after=60, owner="new").acquire()
        self.assertEqual(new.holder()["owner"], "new")
        old.held = False
        new.release()

    def test_unreadable_lock_is_reported(self):
        os.makedirs(os.path.dirname(self.path()))
        with open(self.path(), "w") as fh:
            fh.write("{garbage")
        lock = DeployLock(self.path(), self.clock, stale_after=10**12)
        self.assertEqual(lock.holder()["owner"], "unknown")

    def test_record(self):
        with DeployLock(self.path(), self.clock, owner="me"):
            with open(self.path()) as fh:
                data = json.load(fh)
        self.assertEqual(data["owner"], "me")
        self.assertEqual(data["at"], self.clock.now())

    def test_release_twice_is_harmless(self):
        lock = DeployLock(self.path(), self.clock).acquire()
        lock.release()
        lock.release()
