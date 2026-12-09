import unittest

from docvault import textutil
from docvault.clock import FixedClock, days_ago_iso, parse_iso, to_iso


class TextutilTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(textutil.normalize("  Hello\n\tWORLD  "), "hello world")
        self.assertEqual(textutil.normalize("Straße"), "strasse")

    def test_tokenize(self):
        self.assertEqual(textutil.tokenize("Don't panic, it's Q3-plan!"), ["don't", "panic", "it's", "q3-plan"])

    def test_slugify(self):
        self.assertEqual(textutil.slugify("Quarterly Plan: Q3 / 2026"), "quarterly-plan-q3-2026")
        self.assertEqual(textutil.slugify("Café crème"), "cafe-creme")
        self.assertEqual(textutil.slugify("!!!"), "untitled")
        self.assertEqual(textutil.slugify("../../etc/passwd"), "etc-passwd")
        self.assertLessEqual(len(textutil.slugify("word " * 40)), 60)

    def test_snippet(self):
        body = "a" * 100 + " needle " + "b" * 100
        snip = textutil.snippet(body, "NEEDLE", width=20)
        self.assertIn("needle", snip)
        self.assertTrue(snip.startswith("…") and snip.endswith("…"))
        self.assertEqual(textutil.snippet("short", "zzz"), "short")
        self.assertEqual(textutil.snippet("", "x"), "")


class ClockTest(unittest.TestCase):
    def test_iso_roundtrip(self):
        self.assertEqual(to_iso(1_767_225_600), "2026-01-01T00:00:00Z")
        self.assertEqual(parse_iso("2026-01-01T00:00:00Z"), 1_767_225_600)
        with self.assertRaises(ValueError):
            parse_iso("yesterday")

    def test_fixed_clock(self):
        clock = FixedClock(100)
        clock.advance(5)
        self.assertEqual(clock.now(), 105)
        with self.assertRaises(ValueError):
            clock.advance(-1)

    def test_days_ago(self):
        clock = FixedClock(1_767_225_600 + 86400)
        self.assertEqual(days_ago_iso(clock, 1), "2026-01-01T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
