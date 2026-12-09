import unittest

from deploykit import templating
from deploykit.errors import TemplateError


class TemplatingTests(unittest.TestCase):
    def test_placeholders(self):
        self.assertEqual(templating.placeholders("a {release} b {target} {release}"), ["release", "target"])
        self.assertEqual(templating.placeholders("echo ${{HOME}} {{release}}"), [])

    def test_render(self):
        values = {"release": "20260101000000", "target": "web"}
        self.assertEqual(templating.render("deploy {target}@{release}", values), "deploy web@20260101000000")

    def test_escaped_braces(self):
        self.assertEqual(templating.render("echo ${{HOME}} {release}", {"release": "r"}), "echo ${HOME} r")

    def test_none_renders_empty(self):
        self.assertEqual(templating.render("[{ref}]", {"ref": None}), "[]")

    def test_quote_is_applied_to_values(self):
        self.assertEqual(templating.render("a {ref} {{b}}", {"ref": "x y"}, quote=lambda v: f"<{v}>"), "a <x y> {b}")

    def test_unknown_placeholder(self):
        with self.assertRaises(TemplateError):
            templating.render("{nope}", {"release": "r"})

    def test_other_braces_are_left_alone(self):
        self.assertEqual(templating.render("awk '{ print $1 }'", {}), "awk '{ print $1 }'")


if __name__ == "__main__":
    unittest.main()
