import unittest

from jobrunner.errors import HookError
from jobrunner.hooks import EVENTS, HookManager


class HookTests(unittest.TestCase):
    def test_handlers_run_in_registration_order(self) -> None:
        hooks = HookManager()
        seen = []
        hooks.register("run_start", lambda event, **p: seen.append(("first", p["run_id"])))
        hooks.register("run_start", lambda event, **p: seen.append(("second", p["run_id"])))
        hooks.fire("run_start", run_id="r1", jobs=[])
        self.assertEqual(seen, [("first", "r1"), ("second", "r1")])

    def test_failure_is_recorded_not_raised(self) -> None:
        hooks = HookManager()

        def broken(event, **payload):
            raise ValueError("nope")

        hooks.register("run_end", broken)
        with self.assertLogs("jobrunner.hooks", "WARNING"):
            hooks.fire("run_end", run_id="r", results=[])
        self.assertEqual(len(hooks.failures), 1)
        self.assertEqual(hooks.failures[0].event, "run_end")
        self.assertIn("broken", hooks.failures[0].handler)

    def test_strict_raises_hook_error(self) -> None:
        hooks = HookManager(strict=True)
        hooks.register("job_start", lambda event, **p: 1 / 0)
        with self.assertRaises(HookError) as ctx:
            hooks.fire("job_start", run_id="r", job=None, attempt=1)
        self.assertIsInstance(ctx.exception.cause, ZeroDivisionError)

    def test_unknown_event(self) -> None:
        hooks = HookManager()
        with self.assertRaises(ValueError):
            hooks.register("job_done", print)
        with self.assertRaises(ValueError):
            hooks.fire("job_done")

    def test_register_all_and_unregister(self) -> None:
        hooks = HookManager()
        seen = []

        def handler(event, **payload):
            seen.append(event)

        hooks.register_all(handler)
        for event in EVENTS:
            self.assertEqual(hooks.handlers(event), [handler])
        self.assertTrue(hooks.unregister("run_end", handler))
        self.assertFalse(hooks.unregister("run_end", handler))
        hooks.fire("run_end", run_id="r", results=[])
        self.assertEqual(seen, [])

    def test_decorator(self) -> None:
        hooks = HookManager()

        @hooks.on("job_skip")
        def on_skip(event, **payload):
            return None

        self.assertEqual(hooks.handlers("job_skip"), [on_skip])
