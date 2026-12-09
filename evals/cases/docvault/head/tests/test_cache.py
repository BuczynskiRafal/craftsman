import unittest

from docvault.cache import TTLCache
from docvault.clock import FixedClock


class TTLCacheTest(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock()
        self.cache = TTLCache(self.clock, ttl=10, max_entries=3)

    def test_get_returns_none_on_miss(self):
        self.assertIsNone(self.cache.get("nope"))
        self.assertEqual(self.cache.stats()["misses"], 1)

    def test_values_expire_after_ttl(self):
        self.cache.set("a", 1)
        self.clock.advance(9)
        self.assertEqual(self.cache.get("a"), 1)
        self.clock.advance(1)
        self.assertIsNone(self.cache.get("a"))

    def test_per_entry_ttl(self):
        self.cache.set("a", 1, ttl=2)
        self.clock.advance(3)
        self.assertIsNone(self.cache.get("a"))

    def test_zero_is_cached(self):
        self.cache.set("level", 0)
        self.assertEqual(self.cache.get("level"), 0)

    def test_none_cannot_be_cached(self):
        with self.assertRaises(ValueError):
            self.cache.set("a", None)

    def test_least_recently_used_is_evicted(self):
        for key in "abc":
            self.cache.set(key, key)
        self.cache.get("a")
        self.cache.set("d", "d")
        self.assertIsNone(self.cache.get("b"))
        self.assertEqual(self.cache.get("a"), "a")
        self.assertEqual(len(self.cache), 3)

    def test_invalidate_prefix(self):
        self.cache.set("perm:1:1", 1)
        self.cache.set("perm:1:2", 2)
        self.cache.set("perm:11:1", 3)
        self.assertEqual(self.cache.invalidate_prefix("perm:1:"), 2)
        self.assertEqual(self.cache.get("perm:11:1"), 3)

    def test_invalidate_where_and_clear(self):
        self.cache.set("x1", 1)
        self.cache.set("y1", 1)
        self.assertEqual(self.cache.invalidate_where(lambda k: k.startswith("x")), 1)
        self.assertTrue(self.cache.invalidate("y1"))
        self.assertFalse(self.cache.invalidate("y1"))
        self.cache.set("z", 1)
        self.cache.clear()
        self.assertEqual(len(self.cache), 0)

    def test_get_or_set_computes_once(self):
        calls = []

        def compute():
            calls.append(1)
            return 42

        self.assertEqual(self.cache.get_or_set("k", compute), 42)
        self.assertEqual(self.cache.get_or_set("k", compute), 42)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
