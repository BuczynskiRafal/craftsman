import unittest

from ingestor.cache import MISSING, LRUCache


class LRUCacheTest(unittest.TestCase):
    def test_get_put(self):
        cache = LRUCache(2)
        self.assertIs(cache.get("a"), MISSING)
        cache.put("a", 1)
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.stats(), {"size": 1, "hits": 1, "misses": 1, "hit_rate": 0.5})

    def test_evicts_least_recently_used(self):
        cache = LRUCache(2)
        cache.put("a", 1)
        cache.put("b", 2)
        cache.get("a")
        cache.put("c", 3)
        self.assertIn("a", cache)
        self.assertNotIn("b", cache)
        self.assertEqual(len(cache), 2)

    def test_none_is_a_cached_value(self):
        cache = LRUCache(2)
        cache.put("a", None)
        self.assertIsNone(cache.get("a"))

    def test_zero_size_disables(self):
        cache = LRUCache(0)
        cache.put("a", 1)
        self.assertIs(cache.get("a"), MISSING)

    def test_clear(self):
        cache = LRUCache(2)
        cache.put("a", 1)
        cache.clear()
        self.assertEqual(len(cache), 0)

    def test_negative_size(self):
        with self.assertRaises(ValueError):
            LRUCache(-1)


if __name__ == "__main__":
    unittest.main()
