import unittest

from shopcart.cache import AccountCache, TTLCache, make_key
from shopcart.clock import FixedClock


class TTLCacheTest(unittest.TestCase):
    def setUp(self):
        self.clock = FixedClock()
        self.cache = TTLCache(self.clock, ttl_seconds=10, max_entries=3)

    def test_expiry(self):
        self.cache.set(("a",), 1)
        self.assertEqual(self.cache.get(("a",)), 1)
        self.clock.advance(seconds=10)
        self.assertIsNone(self.cache.get(("a",)))
        self.assertEqual((self.cache.hits, self.cache.misses), (1, 1))

    def test_get_or_compute_computes_once(self):
        calls = []
        for _ in range(3):
            self.cache.get_or_compute(("k",), lambda: calls.append(1) or len(calls))
        self.assertEqual(len(calls), 1)

    def test_evicts_least_recent(self):
        for name in "abc":
            self.cache.set((name,), name)
        self.cache.get(("a",))
        self.cache.set(("d",), "d")
        self.assertIsNone(self.cache.get(("b",)))
        self.assertEqual(self.cache.get(("a",)), "a")

    def test_invalidate_prefix(self):
        self.cache.set(("p", 1), 1)
        self.cache.set(("p", 2), 2)
        self.cache.set(("q", 1), 3)
        self.assertEqual(self.cache.invalidate_prefix(("p",)), 2)
        self.assertEqual(len(self.cache), 1)

    def test_make_key(self):
        self.assertEqual(make_key("products", "retail", None), ("products", "retail", "*"))


class AccountCacheTest(unittest.TestCase):
    def test_scopes_are_separate(self):
        cache = AccountCache(TTLCache(FixedClock()))
        cache.scope("alice").get_or_compute(("orders",), lambda: ["a"])
        self.assertEqual(cache.scope("bob").get_or_compute(("orders",), lambda: ["b"]), ["b"])
        self.assertEqual(cache.scope("alice").clear(), 1)
        self.assertEqual(cache.scope("alice").get_or_compute(("orders",), lambda: ["a2"]), ["a2"])
        self.assertEqual(cache.scope("bob").get_or_compute(("orders",), lambda: ["x"]), ["b"])


if __name__ == "__main__":
    unittest.main()
