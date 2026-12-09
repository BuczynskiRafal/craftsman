import unittest

from ingestor.streams import chunked, drain, peek, take


def numbers(n):
    yield from range(n)


class StreamsTest(unittest.TestCase):
    def test_take(self):
        self.assertEqual(take(numbers(5), 2), [0, 1])
        self.assertEqual(take(numbers(1), 3), [0])
        self.assertEqual(take([], 3), [])

    def test_peek_keeps_everything(self):
        head, stream = peek(numbers(4), 2)
        self.assertEqual(head, [0, 1])
        self.assertEqual(list(stream), [0, 1, 2, 3])

    def test_peek_empty(self):
        head, stream = peek(numbers(0))
        self.assertEqual(head, [])
        self.assertEqual(list(stream), [])

    def test_chunked(self):
        self.assertEqual(list(chunked(numbers(5), 2)), [[0, 1], [2, 3], [4]])
        self.assertEqual(list(chunked([], 2)), [])
        with self.assertRaises(ValueError):
            list(chunked([1], 0))

    def test_drain(self):
        self.assertEqual(drain(numbers(7)), 7)


if __name__ == "__main__":
    unittest.main()
