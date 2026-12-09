import os

from deploykit import activation
from deploykit.errors import ReleaseError

from .support import TargetFixture


class ActivationTests(TargetFixture):
    def test_activate_switches_relative_link(self):
        layout = self.make_target().layout.ensure()
        self.make_release(layout, "20260101000000")
        self.make_release(layout, "20260102000000")
        self.assertIsNone(activation.activate(layout, "20260101000000"))
        self.assertEqual(os.readlink(layout.current_link), os.path.join("releases", "20260101000000"))
        self.assertEqual(activation.activate(layout, "20260102000000"), "20260101000000")
        self.assertTrue(os.path.isfile(os.path.join(layout.current_link, "app.py")))

    def test_activate_missing_release(self):
        layout = self.make_target().layout.ensure()
        with self.assertRaises(ReleaseError):
            activation.activate(layout, "20260101000000")

    def test_deactivate(self):
        layout = self.make_target().layout.ensure()
        self.make_release(layout, "20260101000000")
        activation.activate(layout, "20260101000000")
        self.assertTrue(activation.deactivate(layout))
        self.assertFalse(activation.deactivate(layout))
