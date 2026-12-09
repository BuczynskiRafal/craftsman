import io
import logging
import unittest

from jobrunner import logutil


class LogutilTests(unittest.TestCase):
    def test_levels(self) -> None:
        self.assertEqual([logutil.level_for(v) for v in (0, 1, 2, 5)], [logging.WARNING, logging.INFO, logging.DEBUG, logging.DEBUG])

    def test_configure_and_unconfigure(self) -> None:
        stream = io.StringIO()
        handler = logutil.configure(1, stream)
        try:
            logging.getLogger("jobrunner.test").info("hello")
            logging.getLogger("jobrunner.test").debug("hidden")
        finally:
            logutil.unconfigure(handler)
        self.assertIn("INFO    [MainThread] jobrunner.test: hello", stream.getvalue())
        self.assertNotIn("hidden", stream.getvalue())
        self.assertEqual(logging.getLogger("jobrunner").level, logging.NOTSET)
