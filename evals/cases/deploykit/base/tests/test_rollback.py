from deploykit import activation, releases, rollback
from deploykit.errors import ReleaseError
from deploykit.logs import MemoryLog

from .support import TargetFixture

IDS = ["20260101000000", "20260102000000", "20260103000000"]


class RollbackTests(TargetFixture):
    def setUp(self):
        super().setUp()
        self.layout = self.make_target().layout.ensure()
        for rid in IDS:
            self.make_release(self.layout, rid)
        activation.activate(self.layout, IDS[-1])

    def test_one_step(self):
        log = MemoryLog(self.clock)
        self.assertEqual(rollback.rollback(self.layout, log=log), (IDS[2], IDS[1]))
        self.assertEqual(releases.current_release(self.layout), IDS[1])
        self.assertEqual(log.records[-1]["event"], "rollback")
        self.assertEqual(releases.list_releases(self.layout), IDS)

    def test_two_steps_and_again(self):
        rollback.rollback(self.layout, steps=2)
        self.assertEqual(releases.current_release(self.layout), IDS[0])
        with self.assertRaises(ReleaseError):
            rollback.rollback(self.layout)

    def test_to(self):
        rollback.rollback(self.layout, to=IDS[0])
        self.assertEqual(releases.current_release(self.layout), IDS[0])
        rollback.rollback(self.layout, to=IDS[2])
        self.assertEqual(releases.current_release(self.layout), IDS[2])
        with self.assertRaises(ReleaseError):
            rollback.rollback(self.layout, to=IDS[2])
        with self.assertRaises(ReleaseError):
            rollback.rollback(self.layout, to="20250101000000")

    def test_too_many_steps(self):
        with self.assertRaises(ReleaseError):
            rollback.rollback(self.layout, steps=3)
        with self.assertRaises(ReleaseError):
            rollback.rollback(self.layout, steps=0)

    def test_nothing_deployed(self):
        activation.deactivate(self.layout)
        with self.assertRaises(ReleaseError):
            rollback.rollback(self.layout)

    def test_rollback_target_does_not_activate(self):
        self.assertEqual(rollback.rollback_target(self.layout), IDS[1])
        self.assertEqual(releases.current_release(self.layout), IDS[2])
