import unittest

from metricsd.rollup import RollupRow, RollupStore, compute_rollup, rollup_series, run_rollups
from tests.helpers import HOUR, MINUTE, SECOND, T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")
FIVE_MIN = 5 * MINUTE


def row(start: int, width: int = FIVE_MIN, value: float = 1.0) -> RollupRow:
    return RollupRow(start, start + width, 1, value, value, value, value)


class ComputeTests(unittest.TestCase):
    def test_rows_per_bucket(self) -> None:
        points = [(T0 + 10 * SECOND, 1.0), (T0 + 70 * SECOND, 3.0), (T0 + 130 * SECOND, 2.0), (T0 + 320 * SECOND, 5.0)]
        rows = compute_rollup(points, FIVE_MIN)
        self.assertEqual(
            rows,
            [
                RollupRow(T0, T0 + FIVE_MIN, 3, 6.0, 1.0, 3.0, 2.0),
                RollupRow(T0 + FIVE_MIN, T0 + 2 * FIVE_MIN, 1, 5.0, 5.0, 5.0, 5.0),
            ],
        )
        self.assertEqual(rows[0].width, FIVE_MIN)
        self.assertEqual(rows[0].avg, 2.0)
        self.assertEqual(rows[0].stat("max"), 3.0)
        self.assertEqual(rows[0].stat("count"), 3.0)

    def test_unknown_stat(self) -> None:
        with self.assertRaises(ValueError):
            row(T0).stat("p50")

    def test_rollup_series_aligns_start(self) -> None:
        store = make_store({CPU_A: [(T0 + 10 * SECOND, 1.0), (T0 + 200 * SECOND, 2.0), (T0 + 400 * SECOND, 4.0)]})
        rows = rollup_series(store, CPU_A, FIVE_MIN, start_ms=T0 + 250 * SECOND)
        self.assertEqual([r.start for r in rows], [T0, T0 + FIVE_MIN])
        self.assertEqual(rows[0].count, 2)


class RollupStoreTests(unittest.TestCase):
    def test_update_replaces_rows_of_the_same_bucket(self) -> None:
        rollups = RollupStore()
        rollups.update(CPU_A, [row(T0)])
        rollups.update(
            CPU_A,
            [RollupRow(T0, T0 + FIVE_MIN, 2, 3.0, 1.0, 2.0, 2.0), RollupRow(T0 + FIVE_MIN, T0 + 2 * FIVE_MIN, 1, 4.0, 4.0, 4.0, 4.0)],
        )
        rows = rollups.rows(CPU_A, FIVE_MIN)
        self.assertEqual([(r.start, r.count) for r in rows], [(T0, 2), (T0 + FIVE_MIN, 1)])
        self.assertEqual(rollups.row_count(), 2)

    def test_rows_window_and_keys(self) -> None:
        rollups = RollupStore()
        rollups.update(CPU_A, [row(T0 + i * FIVE_MIN) for i in range(4)])
        rollups.update(CPU_B, [row(T0, HOUR)])
        self.assertEqual(len(rollups.rows(CPU_A, FIVE_MIN, T0 + FIVE_MIN, T0 + 3 * FIVE_MIN)), 2)
        self.assertEqual(rollups.keys(), [CPU_A, CPU_B])
        self.assertEqual(rollups.keys(HOUR), [CPU_B])
        self.assertEqual(rollups.widths(), [FIVE_MIN, HOUR])

    def test_delete_before(self) -> None:
        rollups = RollupStore()
        rollups.update(CPU_A, [row(T0 + i * FIVE_MIN) for i in range(4)])
        self.assertEqual(rollups.delete_before(T0 + 2 * FIVE_MIN), 2)
        self.assertEqual([r.start for r in rollups.rows(CPU_A, FIVE_MIN)], [T0 + 2 * FIVE_MIN, T0 + 3 * FIVE_MIN])
        self.assertEqual(rollups.delete_before(T0 + 100 * HOUR), 2)
        self.assertEqual(rollups.keys(), [])


class RunRollupsTests(unittest.TestCase):
    def test_every_series_and_width(self) -> None:
        store = make_store(
            {
                CPU_A: [(T0 + 10 * SECOND, 1.0), (T0 + 400 * SECOND, 2.0)],
                CPU_B: [(T0 + 20 * SECOND, 5.0)],
            }
        )
        rollups = RollupStore()
        written = run_rollups(store, rollups, [FIVE_MIN, HOUR])
        self.assertEqual(written, 5)
        self.assertEqual([r.count for r in rollups.rows(CPU_A, HOUR)], [2])


if __name__ == "__main__":
    unittest.main()
