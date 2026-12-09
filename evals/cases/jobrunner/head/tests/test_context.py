import unittest

from jobrunner.context import JobContext


class ContextTests(unittest.TestCase):
    def test_output_of(self) -> None:
        ctx = JobContext(name="b", run_id="r", upstream={"a": 3})
        self.assertEqual(ctx.output_of("a"), 3)
        with self.assertRaises(KeyError):
            ctx.output_of("z")

    def test_param_and_retry(self) -> None:
        ctx = JobContext(name="b", run_id="r", attempt=2, params={"x": 1})
        self.assertEqual(ctx.param("x"), 1)
        self.assertEqual(ctx.param("y", 5), 5)
        self.assertTrue(ctx.is_retry)
        self.assertFalse(JobContext(name="b", run_id="r").is_retry)

    def test_should_stop(self) -> None:
        ctx = JobContext(name="b", run_id="r", worker="jobrunner_0")
        self.assertFalse(ctx.should_stop())
        ctx.stop.set()
        self.assertTrue(ctx.should_stop())
        self.assertEqual(ctx.worker, "jobrunner_0")

    def test_contexts_do_not_share_the_stop_event(self) -> None:
        a, b = JobContext(name="a", run_id="r"), JobContext(name="b", run_id="r")
        a.stop.set()
        self.assertFalse(b.should_stop())
