import unittest
from datetime import timedelta

from authsvc.errors import RateLimited
from tests.helpers import make_service


class RateLimitTest(unittest.TestCase):
    def setUp(self):
        self.svc = make_service()
        self.limiter = self.svc.limiter

    def test_limit_and_retry_after(self):
        window = timedelta(minutes=10)
        for expected in (1, 2, 3):
            self.assertEqual(self.limiter.hit("k", 3, window), expected)
        self.svc.clock.advance(minutes=4)
        with self.assertRaises(RateLimited) as caught:
            self.limiter.hit("k", 3, window)
        self.assertEqual(caught.exception.retry_after, 360)
        self.assertEqual(self.limiter.remaining("k", 3, window), 0)

    def test_window_resets(self):
        window = timedelta(minutes=10)
        for _ in range(3):
            self.limiter.hit("k", 3, window)
        self.svc.clock.advance(minutes=10)
        self.assertEqual(self.limiter.hit("k", 3, window), 1)

    def test_reset(self):
        self.limiter.hit("k", 1, timedelta(minutes=1))
        self.limiter.reset("k")
        self.assertEqual(self.limiter.remaining("k", 1, timedelta(minutes=1)), 1)


if __name__ == "__main__":
    unittest.main()
