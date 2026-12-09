import unittest

from deploykit import formatting


class FormattingTests(unittest.TestCase):
    def test_human_size(self):
        self.assertEqual(formatting.human_size(0), "0 B")
        self.assertEqual(formatting.human_size(1023), "1023 B")
        self.assertEqual(formatting.human_size(1536), "1.5 KiB")
        self.assertEqual(formatting.human_size(5 * 1024**3), "5.0 GiB")

    def test_human_duration(self):
        self.assertEqual(formatting.human_duration(None), "-")
        self.assertEqual(formatting.human_duration(0.25), "250ms")
        self.assertEqual(formatting.human_duration(12.44), "12.4s")
        self.assertEqual(formatting.human_duration(185), "3m 05s")
        self.assertEqual(formatting.human_duration(7260), "2h 01m")

    def test_plural(self):
        self.assertEqual(formatting.plural(1, "file"), "1 file")
        self.assertEqual(formatting.plural(2, "file"), "2 files")

    def test_table(self):
        text = formatting.table([("a", "bbb"), ("cc", "d")], headers=("x", "y"))
        self.assertEqual(text.splitlines(), ["x   y", "a   bbb", "cc  d"])
        self.assertEqual(formatting.table([]), "")


if __name__ == "__main__":
    unittest.main()
