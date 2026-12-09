import math
import unittest

from metricsd.errors import ValidationError
from metricsd.model import Sample
from metricsd.validation import validate_labels, validate_name, validate_sample, validate_value


class ValidationTests(unittest.TestCase):
    def test_names(self) -> None:
        for name in ("cpu", "http_requests_total", "ns:metric", "_x"):
            validate_name(name)
        for name in ("", "1cpu", "cpu-load", "a b"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                validate_name(name)

    def test_labels(self) -> None:
        validate_labels({"host": "a"})
        with self.assertRaises(ValidationError):
            validate_labels({"__name__": "x"})
        with self.assertRaises(ValidationError):
            validate_labels({"bad-name": "x"})
        with self.assertRaises(ValidationError):
            validate_labels({f"l{i}": "x" for i in range(40)})
        with self.assertRaises(ValidationError):
            validate_labels({"a": "x" * 2000})

    def test_values(self) -> None:
        validate_value(1)
        validate_value(-0.5)
        for value in (math.nan, math.inf, True, "1"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_value(value)

    def test_sample(self) -> None:
        validate_sample(Sample("cpu", 0.5, labels={"host": "a"}))
        with self.assertRaises(ValidationError):
            validate_sample(Sample("cpu", math.nan))


if __name__ == "__main__":
    unittest.main()
