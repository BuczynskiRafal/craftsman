import os

from deploykit.context import DeployContext, DeployOptions, context_for
from deploykit.logs import EventLog, MemoryLog

from .support import TargetFixture


class ContextTests(TargetFixture):
    def test_defaults(self):
        target = self.make_target()
        ctx = context_for(target, clock=self.clock)
        self.assertIsInstance(ctx.log, EventLog)
        self.assertEqual(ctx.log.path, target.layout.log_file)
        self.assertTrue(ctx.user)
        self.assertFalse(ctx.options.dry_run)
        self.assertEqual(ctx.name, "web")
        self.assertEqual(ctx.layout, target.layout)

    def test_command_env(self):
        target = self.make_target(env={"APP_ENV": "prod"})
        ctx = context_for(target, clock=self.clock, user="ana", options=DeployOptions(ref="v1.2"))
        env = ctx.command_env("20260101000000", "/srv/web/releases/20260101000000")
        self.assertEqual(env["APP_ENV"], "prod")
        self.assertEqual(env["DEPLOYKIT_TARGET"], "web")
        self.assertEqual(env["DEPLOYKIT_USER"], "ana")
        self.assertEqual(env["DEPLOYKIT_REF"], "v1.2")
        self.assertEqual(env["DEPLOYKIT_RELEASE"], "20260101000000")
        self.assertEqual(env["DEPLOYKIT_RELEASE_PATH"], "/srv/web/releases/20260101000000")
        self.assertNotIn("DEPLOYKIT_RELEASE", ctx.command_env())
        self.assertEqual(target.env, {"APP_ENV": "prod"})

    def test_payload(self):
        target = self.make_target()
        ctx = DeployContext(target, clock=self.clock, log=MemoryLog(self.clock), user="ci")
        payload = ctx.payload("r1", previous="r0")
        self.assertEqual(payload["release"], "r1")
        self.assertEqual(payload["previous"], "r0")
        self.assertIs(payload["target"], target)
        self.assertIs(payload["options"], ctx.options)
        self.assertFalse(os.path.exists(target.layout.log_file))
