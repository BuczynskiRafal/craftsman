import datetime as dt
import unittest

from ingestor.errors import ConfigError, ValidationError
from ingestor.schema import schema_from_dict
from ingestor.validate import check_record, duplicate_unique_values, validate_records, validate_stream

SCHEMA = schema_from_dict(
    {
        "fields": [
            {"name": "id", "type": "int", "required": True, "unique": True},
            {"name": "email", "pattern": "^[^@]+@[^@]+$"},
            {"name": "plan", "choices": ["free", "pro"]},
            {"name": "seats", "type": "int", "min": 1, "max": 10},
            {"name": "since", "type": "date"},
        ]
    }
)


class CheckRecordTest(unittest.TestCase):
    def test_converts_valid_record(self):
        out, errors = check_record({"id": "1", "seats": "3", "since": "2024-01-31", "x": "y"}, SCHEMA)
        self.assertEqual(errors, [])
        self.assertEqual(out["id"], 1)
        self.assertEqual(out["since"], dt.date(2024, 1, 31))
        self.assertEqual(out["x"], "y")

    def test_collects_every_error(self):
        _, errors = check_record({"id": "", "email": "nope", "plan": "gold", "seats": "11"}, SCHEMA)
        self.assertEqual(len(errors), 4)
        self.assertIn("id: required", errors)

    def test_bad_type(self):
        _, errors = check_record({"id": "x"}, SCHEMA)
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("id:"))

    def test_extra_fields(self):
        strict = schema_from_dict({"fields": [{"name": "a"}], "allow_extra": False})
        _, errors = check_record({"a": "1", "b": "2"}, strict)
        self.assertEqual(errors, ["unexpected fields: b"])

    def test_input_is_not_modified(self):
        record = {"id": "5"}
        check_record(record, SCHEMA)
        self.assertEqual(record, {"id": "5"})


class ValidateRecordsTest(unittest.TestCase):
    def test_splits_valid_and_rejects(self):
        result = validate_records([{"id": "1"}, {"id": "x"}, {"id": "3"}], SCHEMA)
        self.assertEqual([r["id"] for r in result.valid], [1, 3])
        self.assertEqual([r.index for r in result.rejects], [1])

    def test_fail_mode_raises(self):
        with self.assertRaises(ValidationError):
            validate_records([{"id": "1"}, {"id": "x"}], SCHEMA, on_invalid="fail")

    def test_unknown_mode(self):
        with self.assertRaises(ConfigError):
            validate_records([], SCHEMA, on_invalid="ignore")

    def test_unique_rejects_every_record_with_the_value(self):
        records = [{"id": "1"}, {"id": "2"}, {"id": "01"}, {"id": "3"}]
        result = validate_records(records, SCHEMA)
        self.assertEqual([r["id"] for r in result.valid], [2, 3])
        self.assertEqual([r.index for r in result.rejects], [0, 2])
        self.assertIn("duplicate value", result.rejects[0].errors[0])

    def test_duplicate_unique_values(self):
        dupes = duplicate_unique_values([{"id": "1"}, {"id": "1"}, {"id": "2"}], SCHEMA)
        self.assertEqual(dupes, {"id": {1}})

    def test_reject_to_dict_is_json_ready(self):
        result = validate_records([{"id": "x", "since": "2024-01-01"}], SCHEMA)
        data = result.rejects[0].to_dict()
        self.assertEqual(data["index"], 0)
        self.assertEqual(data["record"]["since"], "2024-01-01")


class ValidateStreamTest(unittest.TestCase):
    def test_yields_valid_and_reports_rejects(self):
        rejects = []
        out = list(validate_stream([{"id": "1"}, {"id": "x"}, {"id": "3"}], SCHEMA, on_reject=rejects.append))
        self.assertEqual([r["id"] for r in out], [1, 3])
        self.assertEqual([r.index for r in rejects], [1])

    def test_start_index(self):
        rejects = []
        list(validate_stream([{"id": "x"}], SCHEMA, on_reject=rejects.append, start_index=40))
        self.assertEqual(rejects[0].index, 40)

    def test_without_callback_rejects_are_dropped(self):
        self.assertEqual(list(validate_stream([{"id": "x"}], SCHEMA)), [])

    def test_unique_values(self):
        rejects = []
        out = list(validate_stream([{"id": "7"}, {"id": "8"}, {"id": "7"}], SCHEMA, on_reject=rejects.append))
        self.assertEqual([r["id"] for r in out], [8])
        self.assertEqual(len(rejects), 2)

    def test_unique_values_of_a_generator(self):
        rejects = []
        records = ({"id": value} for value in ("7", "8", "7", "9"))
        out = list(validate_stream(records, SCHEMA, on_reject=rejects.append))
        self.assertEqual([r["id"] for r in out], [8, 9])
        self.assertEqual([r.index for r in rejects], [0, 2])

    def test_fail_mode(self):
        with self.assertRaises(ValidationError):
            list(validate_stream([{"id": "x"}], SCHEMA, on_invalid="fail"))


if __name__ == "__main__":
    unittest.main()
