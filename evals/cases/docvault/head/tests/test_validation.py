import unittest

from docvault import validation
from docvault.errors import BadRequest


class ValidationTest(unittest.TestCase):
    def test_title(self):
        self.assertEqual(validation.clean_title("  Plan "), "Plan")
        for bad in (None, "", "   ", 5, "x" * 201):
            with self.assertRaises(BadRequest):
                validation.clean_title(bad)

    def test_email(self):
        self.assertEqual(validation.clean_email("Ann@Example.COM"), "ann@example.com")
        with self.assertRaises(BadRequest):
            validation.clean_email("no-at-sign")

    def test_tags_are_lowercased_and_deduplicated(self):
        self.assertEqual(validation.clean_tags(["Ops", "ops", "q3_plan"]), ["ops", "q3_plan"])
        with self.assertRaises(BadRequest):
            validation.clean_tags(["has space"])
        with self.assertRaises(BadRequest):
            validation.clean_tags("ops")
        with self.assertRaises(BadRequest):
            validation.clean_tags([f"t{i}" for i in range(21)])

    def test_require_int(self):
        self.assertEqual(validation.require_int("12", "n"), 12)
        self.assertEqual(validation.require_int(3, "n", minimum=1, maximum=3), 3)
        for bad in (True, "x", 1.5, None):
            with self.assertRaises(BadRequest):
                validation.require_int(bad, "n")
        with self.assertRaises(BadRequest):
            validation.require_int(0, "n", minimum=1)

    def test_filename_keeps_last_component(self):
        self.assertEqual(validation.clean_filename("report.pdf"), "report.pdf")
        self.assertEqual(validation.clean_filename("../../etc/passwd"), "passwd")
        self.assertEqual(validation.clean_filename("C:\\Users\\ann\\notes.txt"), "notes.txt")
        self.assertEqual(validation.clean_filename("bad\x00name.txt"), "badname.txt")

    def test_filename_rejects_dots_and_hidden(self):
        for bad in ("..", ".", "dir/..", ".env", "", "a/"):
            with self.assertRaises(BadRequest):
                validation.clean_filename(bad)

    def test_long_filename_keeps_extension(self):
        name = validation.clean_filename("x" * 300 + ".pdf")
        self.assertEqual(len(name), validation.MAX_FILENAME)
        self.assertTrue(name.endswith(".pdf"))

    def test_visibility_level_content_type(self):
        self.assertEqual(validation.clean_visibility("shared"), "shared")
        with self.assertRaises(BadRequest):
            validation.clean_visibility("public")
        self.assertEqual(validation.clean_level("write"), "write")
        with self.assertRaises(BadRequest):
            validation.clean_level("owner")
        self.assertEqual(validation.clean_content_type(None), "application/octet-stream")
        self.assertEqual(validation.clean_content_type("Text/Plain"), "text/plain")
        with self.assertRaises(BadRequest):
            validation.clean_content_type("text/plain; charset=utf-8")


    def test_slug(self):
        self.assertEqual(validation.clean_slug(" Acme-Labs "), "acme-labs")
        for bad in ("a", "-acme", "acme-", "ac--me", "acme labs", "acme/../x", "admin", "x" * 41):
            with self.assertRaises(BadRequest, msg=bad):
                validation.clean_slug(bad)

    def test_order(self):
        self.assertEqual(validation.clean_order("asc"), "asc")
        self.assertEqual(validation.clean_order(" DESC "), "desc")
        for bad in (None, "", "up", "sideways", 1):
            with self.assertRaises(BadRequest, msg=bad):
                validation.clean_order(bad)

if __name__ == "__main__":
    unittest.main()
