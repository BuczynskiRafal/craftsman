import unittest

from deploykit.errors import HookError
from deploykit.hooks import EVENTS, HookRegistry


class HookTests(unittest.TestCase):
    def test_fire_in_registration_order(self):
        calls = []
        reg = HookRegistry()
        reg.register("after_build", lambda **kw: calls.append(("a", kw["release"])))
        reg.register("after_build", lambda **kw: calls.append(("b", kw["release"])))
        reg.fire("after_build", release="r1")
        self.assertEqual(calls, [("a", "r1"), ("b", "r1")])
        self.assertEqual(len(reg), 2)

    def test_veto(self):
        reg = HookRegistry()

        def no(**_):
            raise RuntimeError("frozen")

        reg.register("before_build", no, name="freeze")
        with self.assertRaises(HookError) as ctx:
            reg.fire("before_build", release="r1")
        self.assertIn("freeze", str(ctx.exception))

    def test_after_errors_are_collected(self):
        reg = HookRegistry()

        def broken(**_):
            raise RuntimeError("smtp down")

        reg.register("after_activate", broken, name="mail")
        reg.fire("after_activate", release="r1")
        self.assertEqual(reg.errors[0][:2], ("after_activate", "mail"))

    def test_unknown_event(self):
        reg = HookRegistry()
        with self.assertRaises(ValueError):
            reg.register("on_deploy", lambda **_: None)
        with self.assertRaises(ValueError):
            reg.fire("on_deploy")
        with self.assertRaises(TypeError):
            reg.register("after_build", "not callable")

    def test_every_event_can_be_fired_empty(self):
        reg = HookRegistry()
        for event in EVENTS:
            reg.fire(event)
        self.assertEqual(reg.callbacks("after_build"), [])


if __name__ == "__main__":
    unittest.main()
