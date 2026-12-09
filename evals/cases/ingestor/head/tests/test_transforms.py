import datetime as dt
import decimal
import unittest

from ingestor.errors import TransformError
from ingestor.transforms import REGISTRY, apply_transforms, build_transform, build_transforms


def run(spec, records):
    return build_transform(spec).apply(records)


class RegistryTest(unittest.TestCase):
    def test_known_ops(self):
        for op in ("strip", "lower", "round", "rename", "fill_default", "concat", "filter"):
            self.assertIn(op, REGISTRY)

    def test_bad_specs(self):
        for spec in ({}, {"op": "nope"}, {"op": "strip"}, {"op": "strip", "fields": []},
                     {"op": "strip", "fields": ["a"], "colour": 1}, {"op": "truncate", "field": "a", "length": "3"}):
            with self.subTest(spec=spec), self.assertRaises(TransformError):
                build_transform(spec)

    def test_describe(self):
        self.assertEqual(build_transform({"op": "lower", "fields": ["a"]}).describe(), "lower(fields=['a'])")

    def test_apply_in_order(self):
        transforms = build_transforms([
            {"op": "strip", "fields": ["e"]},
            {"op": "lower", "fields": ["e"]},
            {"op": "filter", "field": "e", "cmp": "ne", "value": "drop@x"},
        ])
        out = apply_transforms([{"e": " A@X "}, {"e": "DROP@x"}], transforms)
        self.assertEqual(list(out), [{"e": "a@x"}])

    def test_apply_transforms_is_lazy(self):
        seen = []

        def source():
            for e in ("A", "B"):
                seen.append(e)
                yield {"e": e}

        stream = apply_transforms(source(), build_transforms([{"op": "lower", "fields": ["e"]}]))
        self.assertEqual(seen, [])
        self.assertEqual(next(stream), {"e": "a"})
        self.assertEqual(seen, ["A"])

    def test_no_transforms(self):
        self.assertEqual(list(apply_transforms([{"a": 1}], [])), [{"a": 1}])

    def test_process_and_stream(self):
        transform = build_transform({"op": "filter", "field": "n", "cmp": "gt", "value": 1})
        self.assertIsNone(transform.process({"n": 1}))
        self.assertEqual(transform.process({"n": 2}), {"n": 2})
        self.assertEqual(list(transform.stream(iter([{"n": 3}, {"n": 0}]))), [{"n": 3}])


class TextTest(unittest.TestCase):
    def test_strip_lower_upper(self):
        self.assertEqual(run({"op": "strip", "fields": ["a", "b.c"]}, [{"a": " x ", "b": {"c": " y"}}]),
                         [{"a": "x", "b": {"c": "y"}}])
        self.assertEqual(run({"op": "lower", "fields": ["a"]}, [{"a": "AbC", "n": 1}]), [{"a": "abc", "n": 1}])
        self.assertEqual(run({"op": "upper", "fields": ["a"]}, [{"a": "abc"}, {"a": None}]), [{"a": "ABC"}, {"a": None}])

    def test_does_not_modify_input(self):
        records = [{"a": " x "}]
        run({"op": "strip", "fields": ["a"]}, records)
        self.assertEqual(records, [{"a": " x "}])

    def test_replace_and_truncate(self):
        self.assertEqual(run({"op": "replace", "field": "a", "old": "-", "new": ""}, [{"a": "1-2-3"}]), [{"a": "123"}])
        self.assertEqual(run({"op": "truncate", "field": "a", "length": 3}, [{"a": "abcdef"}, {"a": "ab"}]),
                         [{"a": "abc"}, {"a": "ab"}])


class NumericTest(unittest.TestCase):
    def test_round_half_up(self):
        out = run({"op": "round", "field": "p", "digits": 1}, [{"p": 2.25}, {"p": "2.35"}, {"p": None}])
        self.assertEqual(out[0]["p"], 2.3)
        self.assertEqual(out[1]["p"], decimal.Decimal("2.4"))
        self.assertIsNone(out[2]["p"])

    def test_round_to_int(self):
        self.assertEqual(run({"op": "round", "field": "p"}, [{"p": 2.5}]), [{"p": 3}])

    def test_scale(self):
        self.assertEqual(run({"op": "scale", "field": "c", "factor": 100}, [{"c": 1.5}]), [{"c": 150.0}])
        self.assertEqual(run({"op": "scale", "field": "c", "factor": 2, "offset": 1}, [{"c": "3"}]),
                         [{"c": decimal.Decimal("7")}])

    def test_blank_cells_are_left_alone(self):
        for spec in ({"op": "round", "field": "p"}, {"op": "scale", "field": "p", "factor": 2},
                     {"op": "clamp", "field": "p", "max": 1}):
            with self.subTest(op=spec["op"]):
                self.assertEqual(run(spec, [{"p": ""}, {"p": "  "}, {}]), [{"p": ""}, {"p": "  "}, {}])

    def test_scale_rejects_text(self):
        with self.assertRaises(TransformError):
            run({"op": "scale", "field": "c", "factor": 2}, [{"c": "abc"}])

    def test_clamp(self):
        out = run({"op": "clamp", "field": "n", "min": 0, "max": 10}, [{"n": -3}, {"n": 5}, {"n": 12}])
        self.assertEqual([r["n"] for r in out], [0, 5, 10])
        with self.assertRaises(TransformError):
            build_transform({"op": "clamp", "field": "n"})
        with self.assertRaises(TransformError):
            build_transform({"op": "clamp", "field": "n", "min": 5, "max": 1})


class FieldsTest(unittest.TestCase):
    def test_rename(self):
        out = run({"op": "rename", "mapping": {"a": "b", "x.y": "z"}}, [{"a": 1, "x": {"y": 2}}, {"c": 3}])
        self.assertEqual(out, [{"x": {}, "b": 1, "z": 2}, {"c": 3}])

    def test_drop_and_select(self):
        self.assertEqual(run({"op": "drop", "fields": ["a"]}, [{"a": 1, "b": 2}]), [{"b": 2}])
        self.assertEqual(run({"op": "select", "fields": ["b", "c"]}, [{"a": 1, "b": 2}]), [{"b": 2, "c": None}])


class FillTest(unittest.TestCase):
    def test_fill_default_only_missing(self):
        out = run({"op": "fill_default", "defaults": {"qty": 1, "note": "-"}},
                  [{"qty": None}, {"qty": 4, "note": "x"}, {}])
        self.assertEqual(out, [{"qty": 1, "note": "-"}, {"qty": 4, "note": "x"}, {"qty": 1, "note": "-"}])

    def test_coalesce(self):
        out = run({"op": "coalesce", "target": "phone", "sources": ["mobile", "home"]},
                  [{"mobile": None, "home": "2"}, {"mobile": "1", "home": "2"}, {}])
        self.assertEqual([r.get("phone") for r in out], ["2", "1", None])


class ComputeTest(unittest.TestCase):
    def test_concat(self):
        out = run({"op": "concat", "target": "name", "fields": ["first", "last"]}, [{"first": "A", "last": None}])
        self.assertEqual(out[0]["name"], "A")

    def test_split(self):
        out = run({"op": "split", "field": "name", "sep": " ", "into": ["first", "last"]}, [{"name": "Ann van Dyke"}])
        self.assertEqual((out[0]["first"], out[0]["last"]), ("Ann", "van Dyke"))

    def test_date_format(self):
        out = run({"op": "date_format", "field": "d", "format": "%d.%m.%Y"}, [{"d": "2024-03-01"}, {"d": dt.date(2024, 1, 2)}])
        self.assertEqual([r["d"] for r in out], ["01.03.2024", "02.01.2024"])
        with self.assertRaises(TransformError):
            run({"op": "date_format", "field": "d", "format": "%Y"}, [{"d": "March"}])


class FilterTest(unittest.TestCase):
    RECORDS = [{"n": "5", "s": "a"}, {"n": 12, "s": "b"}, {"s": "c"}, {"n": "x", "s": "d"}]

    def ids(self, spec):
        return [r["s"] for r in run({"op": "filter", **spec}, self.RECORDS)]

    def test_numeric_comparisons(self):
        self.assertEqual(self.ids({"field": "n", "cmp": "lt", "value": 10}), ["a"])
        self.assertEqual(self.ids({"field": "n", "cmp": "ge", "value": 5}), ["a", "b"])

    def test_presence(self):
        self.assertEqual(self.ids({"field": "n", "cmp": "missing"}), ["c"])
        self.assertEqual(self.ids({"field": "n", "cmp": "present"}), ["a", "b", "d"])

    def test_in_and_negate(self):
        self.assertEqual(self.ids({"field": "s", "cmp": "in", "value": ["a", "c"]}), ["a", "c"])
        self.assertEqual(self.ids({"field": "s", "cmp": "in", "value": ["a", "c"], "negate": True}), ["b", "d"])

    def test_contains_and_eq_text(self):
        self.assertEqual(self.ids({"field": "s", "cmp": "eq", "value": "b"}), ["b"])
        self.assertEqual(self.ids({"field": "s", "cmp": "contains", "value": "d"}), ["d"])

    def test_bad_filter(self):
        with self.assertRaises(TransformError):
            build_transform({"op": "filter", "field": "n", "cmp": "between", "value": 1})
        with self.assertRaises(TransformError):
            build_transform({"op": "filter", "field": "n", "cmp": "in", "value": 1})
        with self.assertRaises(TransformError):
            build_transform({"op": "filter", "field": "n", "cmp": "lt"})


if __name__ == "__main__":
    unittest.main()
