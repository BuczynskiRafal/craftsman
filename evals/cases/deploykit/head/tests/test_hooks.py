import unittest

from deploykit.errors import HookError
from deploykit.hooks import EVENTS, LEGACY_EVENTS, HookRegistry, canonical


class HookTests(unittest.TestCase):
    def test_fire_in_registration_order(self):
        calls = []
        reg = HookRegistry()
        reg.register("post_build", lambda **kw: calls.append(("a", kw["release"])))
        reg.register("post_build", lambda **kw: calls.append(("b", kw["release"])))
        reg.fire("post_build", release="r1")
        self.assertEqual(calls, [("a", "r1"), ("b", "r1")])
        self.assertEqual(len(reg), 2)

    def test_veto(self):
        reg = HookRegistry()

        def no(**_):
            raise RuntimeError("frozen")

        reg.register("pre_build", no, name="freeze")
        with self.assertRaises(HookError) as ctx:
            reg.fire("pre_build", release="r1")
        self.assertIn("freeze", str(ctx.exception))

    def test_after_errors_are_collected(self):
        reg = HookRegistry()

        def broken(**_):
            raise RuntimeError("smtp down")

        reg.register("post_activate", broken, name="mail")
        reg.fire("post_activate", release="r1")
        self.assertEqual(reg.errors[0][:2], ("post_activate", "mail"))

    def test_legacy_names_are_registered_under_new_ones(self):
        reg = HookRegistry()
        calls = []
        reg.register("after_activate", lambda **kw: calls.append(kw["release"]), name="old")
        reg.fire("post_activate", release="r2")
        self.assertEqual(calls, ["r2"])
        self.assertEqual(reg.callbacks("post_activate"), ["old"])
        self.assertEqual(canonical("before_build"), "pre_build")
        self.assertEqual(set(LEGACY_EVENTS.values()), set(EVENTS))

    def test_unknown_event(self):
        reg = HookRegistry()
        with self.assertRaises(ValueError):
            reg.register("on_deploy", lambda **_: None)
        with self.assertRaises(ValueError):
            reg.fire("on_deploy")
        with self.assertRaises(TypeError):
            reg.register("post_build", "not callable")

    def test_every_event_can_be_fired_empty(self):
        reg = HookRegistry()
        for event in EVENTS:
            reg.fire(event)
        self.assertEqual(reg.callbacks("post_build"), [])


if __name__ == "__main__":
    unittest.main()
