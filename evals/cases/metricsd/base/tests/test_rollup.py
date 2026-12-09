import unittest

from metricsd.rollup import RollupRow, RollupStore, compute_rollup, rollup_series, run_rollups
from tests.helpers import T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")


class ComputeTests(unittest.TestCase):
    def test_rows_per_bucket(self) -> None:
        points = [(T0 + 10, 1.0), (T0 + 70, 3.0), (T0 + 130, 2.0), (T0 + 320, 5.0)]
        rows = compute_rollup(points, 300)
        self.assertEqual(
            rows,
            [
                RollupRow(T0, 300, 3, 6.0, 1.0, 3.0, 2.0),
                RollupRow(T0 + 300, 300, 1, 5.0, 5.0, 5.0, 5.0),
            ],
        )
        self.assertEqual(rows[0].avg, 2.0)
        self.assertEqual(rows[0].stat("max"), 3.0)
        self.assertEqual(rows[0].stat("count"), 3.0)

    def test_unknown_stat(self) -> None:
        with self.assertRaises(ValueError):
            RollupRow(T0, 300, 1, 1.0, 1.0, 1.0, 1.0).stat("p50")

    def test_rollup_series_aligns_start(self) -> None:
        store = make_store({CPU_A: [(T0 + 10, 1.0), (T0 + 200, 2.0), (T0 + 400, 4.0)]})
        rows = rollup_series(store, CPU_A, 300, start=T0 + 250)
        self.assertEqual([r.start for r in rows], [T0, T0 + 300])
        self.assertEqual(rows[0].count, 2)


class RollupStoreTests(unittest.TestCase):
    def test_update_replaces_rows_of_the_same_bucket(self) -> None:
        rollups = RollupStore()
        rollups.update(CPU_A, [RollupRow(T0, 300, 1, 1.0, 1.0, 1.0, 1.0)])
        rollups.update(CPU_A, [RollupRow(T0, 300, 2, 3.0, 1.0, 2.0, 2.0), RollupRow(T0 + 300, 300, 1, 4.0, 4.0, 4.0, 4.0)])
        rows = rollups.rows(CPU_A, 300)
        self.assertEqual([(r.start, r.count) for r in rows], [(T0, 2), (T0 + 300, 1)])
        self.assertEqual(rollups.row_count(), 2)

    def test_rows_window_and_keys(self) -> None:
        rollups = RollupStore()
        rollups.update(CPU_A, [RollupRow(T0 + i * 300, 300, 1, 1.0, 1.0, 1.0, 1.0) for i in range(4)])
        rollups.update(CPU_B, [RollupRow(T0, 3600, 1, 1.0, 1.0, 1.0, 1.0)])
        self.assertEqual(len(rollups.rows(CPU_A, 300, T0 + 300, T0 + 900)), 2)
        self.assertEqual(rollups.keys(), [CPU_A, CPU_B])
        self.assertEqual(rollups.keys(3600), [CPU_B])
        self.assertEqual(rollups.widths(), [300, 3600])

    def test_delete_before(self) -> None:
        rollups = RollupStore()
        rollups.update(CPU_A, [RollupRow(T0 + i * 300, 300, 1, 1.0, 1.0, 1.0, 1.0) for i in range(4)])
        self.assertEqual(rollups.delete_before(T0 + 600), 2)
        self.assertEqual([r.start for r in rollups.rows(CPU_A, 300)], [T0 + 600, T0 + 900])
        self.assertEqual(rollups.delete_before(T0 + 99999), 2)
        self.assertEqual(rollups.keys(), [])


class RunRollupsTests(unittest.TestCase):
    def test_every_series_and_width(self) -> None:
        store = make_store(
            {
                CPU_A: [(T0 + 10, 1.0), (T0 + 400, 2.0)],
                CPU_B: [(T0 + 20, 5.0)],
            }
        )
        rollups = RollupStore()
        written = run_rollups(store, rollups, [300, 3600])
        self.assertEqual(written, 5)
        self.assertEqual([r.count for r in rollups.rows(CPU_A, 3600)], [2])


if __name__ == "__main__":
    unittest.main()
