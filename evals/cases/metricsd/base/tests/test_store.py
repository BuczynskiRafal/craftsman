import threading
import unittest

from metricsd.labels import Matcher
from metricsd.store import SeriesStore
from tests.helpers import T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")
MEM_A = key("mem", host="a")


class AppendTests(unittest.TestCase):
    def test_points_stay_sorted(self) -> None:
        store = SeriesStore()
        for ts in (T0 + 20, T0, T0 + 10, T0 + 30):
            store.append(CPU_A, ts, ts - T0)
        self.assertEqual([ts for ts, _ in store.range(CPU_A)], [T0, T0 + 10, T0 + 20, T0 + 30])

    def test_same_timestamp_replaces(self) -> None:
        store = SeriesStore()
        store.append(CPU_A, T0, 1.0)
        store.append(CPU_A, T0 + 10, 2.0)
        store.append(CPU_A, T0, 3.0)
        self.assertEqual(store.range(CPU_A), [(T0, 3.0), (T0 + 10, 2.0)])

    def test_extend_counts(self) -> None:
        store = SeriesStore()
        self.assertEqual(store.extend(CPU_A, [(T0, 1.0), (T0 + 1, 2.0)]), 2)
        self.assertEqual(store.point_count(), 2)


class RangeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = make_store({CPU_A: [(T0 + i * 10, float(i)) for i in range(6)]})

    def test_half_open(self) -> None:
        points = self.store.range(CPU_A, T0 + 10, T0 + 40)
        self.assertEqual([ts for ts, _ in points], [T0 + 10, T0 + 20, T0 + 30])

    def test_open_bounds(self) -> None:
        self.assertEqual(len(self.store.range(CPU_A, None, T0 + 20)), 2)
        self.assertEqual(len(self.store.range(CPU_A, T0 + 40, None)), 2)
        self.assertEqual(len(self.store.range(CPU_A)), 6)

    def test_unknown_key(self) -> None:
        self.assertEqual(self.store.range(MEM_A), [])

    def test_returns_a_copy(self) -> None:
        points = self.store.range(CPU_A, T0, T0 + 30)
        points.clear()
        self.assertEqual(len(self.store.range(CPU_A, T0, T0 + 30)), 3)

    def test_latest_and_first(self) -> None:
        self.assertEqual(self.store.latest(CPU_A), (T0 + 50, 5.0))
        self.assertEqual(self.store.first(CPU_A), (T0, 0.0))
        self.assertIsNone(self.store.latest(MEM_A))


class KeysTests(unittest.TestCase):
    def test_filter_by_name_and_matchers(self) -> None:
        store = make_store({CPU_B: [(T0, 1.0)], CPU_A: [(T0, 1.0)], MEM_A: [(T0, 1.0)]})
        self.assertEqual(store.keys(), [CPU_A, CPU_B, MEM_A])
        self.assertEqual(store.keys("cpu"), [CPU_A, CPU_B])
        self.assertEqual(store.keys("cpu", [Matcher("host", "=", "b")]), [CPU_B])
        self.assertEqual(store.keys(None, [Matcher("host", "=", "a")]), [CPU_A, MEM_A])
        self.assertEqual(store.names(), ["cpu", "mem"])


class DeleteTests(unittest.TestCase):
    def test_delete_before_is_strict(self) -> None:
        store = make_store({CPU_A: [(T0, 1.0), (T0 + 10, 2.0), (T0 + 20, 3.0)], MEM_A: [(T0, 1.0)]})
        self.assertEqual(store.count_before(T0 + 10), 2)
        self.assertEqual(store.delete_before(T0 + 10), 2)
        self.assertEqual(store.range(CPU_A), [(T0 + 10, 2.0), (T0 + 20, 3.0)])
        self.assertNotIn(MEM_A, store)
        self.assertEqual(len(store), 1)

    def test_drop(self) -> None:
        store = make_store({CPU_A: [(T0, 1.0)]})
        self.assertTrue(store.drop(CPU_A))
        self.assertFalse(store.drop(CPU_A))


class DumpTests(unittest.TestCase):
    def test_dump_is_sorted_and_copied(self) -> None:
        store = make_store({CPU_B: [(T0, 2.0)], CPU_A: [(T0, 1.0)]})
        dump = store.dump()
        self.assertEqual([k for k, _ in dump], [CPU_A, CPU_B])
        dump[0][1].append((T0 + 1, 9.0))
        self.assertEqual(len(store.range(CPU_A)), 1)


class ConcurrencyTests(unittest.TestCase):
    def test_parallel_appends_are_not_lost(self) -> None:
        store = SeriesStore()

        def writer(offset: int) -> None:
            for i in range(200):
                store.append(CPU_A, T0 + offset + i * 10, 1.0)

        threads = [threading.Thread(target=writer, args=(n,)) for n in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(store.point_count(), 800)


if __name__ == "__main__":
    unittest.main()
