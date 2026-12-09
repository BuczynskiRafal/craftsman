import os

from deploykit import health
from deploykit.context import context_for
from deploykit.logs import MemoryLog

from .support import FAIL_COMMAND, OK_COMMAND, PYTHON, TargetFixture


class HealthTests(TargetFixture):
    def ctx(self, target, log=None):
        return context_for(target, clock=self.clock, log=log or MemoryLog(self.clock), user="ci")

    def test_no_healthcheck_passes(self):
        self.assertTrue(health.check(self.ctx(self.make_target()), self.tmp))

    def test_passing(self):
        target = self.make_target(healthcheck=OK_COMMAND)
        self.assertTrue(health.check(self.ctx(target), self.tmp))
        self.assertEqual(self.clock.sleeps, [])

    def test_retries_then_fails(self):
        target = self.make_target(healthcheck={"command": FAIL_COMMAND, "retries": 2, "interval": 5})
        log = MemoryLog(self.clock)
        self.assertFalse(health.check(self.ctx(target, log), self.tmp + "/releases/20260101000000"))
        self.assertEqual(self.clock.sleeps, [5.0, 5.0])
        self.assertEqual([r["attempt"] for r in log.records], [1, 2, 3])
        self.assertEqual(log.records[0]["release"], "20260101000000")

    def test_runs_in_release_with_env(self):
        script = "import os, sys; sys.exit(0 if os.path.exists('marker') and os.environ['APP_ENV'] == 'prod' else 1)"
        target = self.make_target(healthcheck=[PYTHON, "-c", script], env={"APP_ENV": "prod"})
        open(self.tmp + "/marker", "w").close()
        self.assertTrue(health.check(self.ctx(target), self.tmp))

    def test_release_is_in_the_environment(self):
        script = "import os, sys; sys.exit(0 if os.environ['DEPLOYKIT_RELEASE'] == 'x' else 1)"
        target = self.make_target(healthcheck=[PYTHON, "-c", script])
        os.makedirs(os.path.join(self.tmp, "x"))
        self.assertTrue(health.check(self.ctx(target), os.path.join(self.tmp, "x")))
