import unittest

from ingestor.errors import SchemaError
from ingestor.schema import load_schema, schema_from_dict

from .helpers import TempDirTestCase


class SchemaTest(unittest.TestCase):
    def test_build(self):
        schema = schema_from_dict(
            {
                "fields": [
                    {"name": "id", "type": "int", "required": True, "unique": True},
                    {"name": "plan", "choices": ["free", "pro"]},
                    {"name": "seats", "type": "int", "min": "1", "max": 10},
                ],
                "allow_extra": False,
            }
        )
        self.assertEqual(schema.names(), ["id", "plan", "seats"])
        self.assertEqual([f.name for f in schema.unique_fields()], ["id"])
        self.assertEqual([f.name for f in schema.required_fields()], ["id"])
        self.assertEqual(schema.field("seats").min, 1)
        self.assertFalse(schema.allow_extra)
        self.assertIsNone(schema.field("nope"))

    def test_errors(self):
        bad = [
            {},
            {"fields": [{"type": "int"}]},
            {"fields": [{"name": "a", "type": "uuid"}]},
            {"fields": [{"name": "a", "colour": "red"}]},
            {"fields": [{"name": "a"}, {"name": "a"}]},
            {"fields": [{"name": "a", "type": "int", "min": "x"}]},
            {"fields": [{"name": "a", "choices": []}]},
            {"fields": [{"name": "a", "pattern": "("}]},
        ]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(SchemaError):
                schema_from_dict(data)


class LoadSchemaTest(TempDirTestCase):
    def test_load(self):
        path = self.write_json("s.json", {"fields": [{"name": "a"}]})
        self.assertEqual(load_schema(path).names(), ["a"])

    def test_load_errors(self):
        with self.assertRaises(SchemaError):
            load_schema(self.tmp / "missing.json")
        with self.assertRaises(SchemaError):
            load_schema(self.write_text("bad.json", "{"))


if __name__ == "__main__":
    unittest.main()
