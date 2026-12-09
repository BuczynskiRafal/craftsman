import unittest

from deploykit.ignore import IgnoreRules


class IgnoreTests(unittest.TestCase):
    def test_defaults(self):
        rules = IgnoreRules()
        self.assertTrue(rules(".git", True))
        self.assertTrue(rules("pkg/__pycache__", True))
        self.assertFalse(rules(".git", False))
        self.assertFalse(rules("app.py", False))

    def test_name_pattern_any_depth(self):
        rules = IgnoreRules(["*.pyc"])
        self.assertTrue(rules("a.pyc", False))
        self.assertTrue(rules("x/y/a.pyc", False))
        self.assertFalse(rules("a.py", False))

    def test_anchored(self):
        rules = IgnoreRules(["/docs/build", "tmp/cache"])
        self.assertTrue(rules("docs/build", True))
        self.assertFalse(rules("x/docs/build", True))
        self.assertTrue(rules("tmp/cache", True))

    def test_star_does_not_cross_slash(self):
        rules = IgnoreRules(["src/*.js"])
        self.assertTrue(rules("src/a.js", False))
        self.assertFalse(rules("src/lib/a.js", False))

    def test_dir_only_and_negation(self):
        rules = IgnoreRules(["logs/", "*.log", "!keep.log"])
        self.assertTrue(rules("logs", True))
        self.assertFalse(rules("logs", False))
        self.assertTrue(rules("x.log", False))
        self.assertFalse(rules("keep.log", False))

    def test_comments_and_blank_lines(self):
        rules = IgnoreRules(["# comment", "", "  "], defaults=False)
        self.assertEqual(rules.rules, [])

    def test_from_missing_file(self):
        self.assertFalse(IgnoreRules.from_file("/nonexistent/.deployignore")("a", False))


if __name__ == "__main__":
    unittest.main()
