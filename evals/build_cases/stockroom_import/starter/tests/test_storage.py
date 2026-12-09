from __future__ import annotations

import json
import os
import threading
import unittest
from unittest import mock

from stockroom import inventory
from stockroom.errors import CorruptStore, StoreBusy
from stockroom.storage import Snapshot, Store, atomic_write, dumps

from tests.helpers import StoreTestCase


class AtomicWriteTests(StoreTestCase):
    def test_replaces_content(self) -> None:
        target = os.path.join(self.tmp, "x.txt")
        atomic_write(target, "one")
        atomic_write(target, "two")
        with open(target, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "two")
        self.assertEqual(self.tmp_files(), [])

    def test_failure_before_replace_keeps_old_file_and_cleans_up(self) -> None:
        target = os.path.join(self.tmp, "x.txt")
        atomic_write(target, "old")
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                atomic_write(target, "new")
        with open(target, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "old")
        self.assertEqual(self.tmp_files(), [])


class LockTests(StoreTestCase):
    def test_second_writer_gets_store_busy(self) -> None:
        other = self.other_store()
        with self.store.lock():
            with self.assertRaises(StoreBusy):
                with other.lock():
                    pass
        with other.lock():
            pass
        self.assertFalse(os.path.exists(self.store.lock_path))

    def test_mutator_refuses_to_write_while_locked(self) -> None:
        self.seed()
        before = open(self.path, encoding="utf-8").read()
        with self.other_store().lock():
            with self.assertRaises(StoreBusy):
                inventory.receive(self.store, "AB-12", 1)
        self.assertEqual(open(self.path, encoding="utf-8").read(), before)

    def test_waits_for_lock_with_injected_sleep(self) -> None:
        sleeps: list[float] = []
        holder = self.other_store()
        ctx = holder.lock()
        ctx.__enter__()

        def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)
            if len(sleeps) == 2:
                ctx.__exit__(None, None, None)

        waiting = Store(self.path, clock=self.clock, lock_timeout=30, poll_interval=0.5, sleep=fake_sleep)
        with waiting.lock():
            pass
        self.assertEqual(sleeps, [0.5, 0.5])

    def test_lock_released_on_exception(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.store.lock():
                raise RuntimeError("boom")
        with self.store.lock():
            pass

    def test_lock_is_exclusive_across_threads(self) -> None:
        inventory.register_item(self.store, "AB-12", "Bolt", quantity=0)
        errors: list[Exception] = []

        def worker() -> None:
            store = Store(self.path, clock=self.clock, lock_timeout=5, poll_interval=0.001)
            for _ in range(5):
                try:
                    inventory.receive(store, "AB-12", 1)
                except Exception as exc:  # pragma: no cover - reported below
                    errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(self.store.read().items["AB-12"].quantity, 20)


class TransactionTests(StoreTestCase):
    def test_commit_once_on_success(self) -> None:
        self.seed()
        with mock.patch("stockroom.storage.atomic_write", wraps=atomic_write) as spy:
            with self.store.transaction() as snap:
                snap.items["AB-12"].name = "Bolt"
                snap.items["CD-34"].name = "Washer"
        self.assertEqual(spy.call_count, 1)
        self.assertEqual(self.store.read().items["AB-12"].name, "Bolt")

    def test_exception_writes_nothing(self) -> None:
        self.seed()
        before = open(self.path, encoding="utf-8").read()
        with self.assertRaises(KeyError):
            with self.store.transaction() as snap:
                snap.items["AB-12"].name = "changed"
                snap.items["missing"]
        self.assertEqual(open(self.path, encoding="utf-8").read(), before)
        self.assertFalse(os.path.exists(self.store.lock_path))


class DocumentTests(StoreTestCase):
    def test_initialize_is_idempotent_and_has_default_location(self) -> None:
        self.store.initialize()
        snap = self.store.read()
        self.assertEqual(list(snap.locations), ["MAIN"])
        self.assertEqual(snap.items, {})

    def test_unknown_version_is_corrupt(self) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "items": {}}, fh)
        with self.assertRaises(CorruptStore):
            self.store.read()

    def test_invalid_json_is_corrupt(self) -> None:
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("{")
        with self.assertRaises(CorruptStore):
            self.store.read()

    def test_missing_store(self) -> None:
        with self.assertRaises(CorruptStore):
            Store(os.path.join(self.tmp, "nope.json")).read()

    def test_dumps_is_stable(self) -> None:
        self.seed()
        snap = self.store.read()
        self.assertEqual(dumps(snap), dumps(Snapshot.from_doc(json.loads(dumps(snap)))))

    def test_timestamps_round_trip_aware(self) -> None:
        self.seed()
        item = self.other_store().read().items["AB-12"]
        self.assertIsNotNone(item.updated_at.tzinfo)


if __name__ == "__main__":
    unittest.main()
