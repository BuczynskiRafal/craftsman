import unittest

from jobrunner.errors import JobDefinitionError
from jobrunner.job import Job, make_job, validate_name


def noop(ctx):
    return None


class JobTests(unittest.TestCase):
    def test_valid_names(self) -> None:
        for name in ("a", "build-docs", "etl.load_2"):
            self.assertEqual(validate_name(name), name)
        for name in ("", "Build", "1st", "a b", "x" * 65):
            with self.assertRaises(JobDefinitionError):
                validate_name(name)

    def test_self_dependency_and_duplicates(self) -> None:
        with self.assertRaises(JobDefinitionError):
            Job("a", noop, ("a",))
        with self.assertRaises(JobDefinitionError):
            Job("a", noop, ("b", "b"))

    def test_params_are_frozen_copies(self) -> None:
        params = {"x": 1}
        job = Job("a", noop, params=params)
        params["x"] = 2
        self.assertEqual(job.params["x"], 1)
        with self.assertRaises(TypeError):
            job.params["x"] = 3  # type: ignore[index]

    def test_timeout_must_be_positive(self) -> None:
        with self.assertRaises(JobDefinitionError):
            Job("a", noop, timeout=0)

    def test_not_callable(self) -> None:
        with self.assertRaises(JobDefinitionError):
            Job("a", "noop")  # type: ignore[arg-type]

    def test_describe(self) -> None:
        job = make_job("b", noop, ["a"], tags={"x", "io"})
        self.assertEqual(job.describe(), "b <- a [io, x]")
        self.assertTrue(job.has_tag("io"))
