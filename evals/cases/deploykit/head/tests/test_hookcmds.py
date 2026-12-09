import os
import shutil
import sys
import tempfile
import unittest

from deploykit import hookcmds
from deploykit.logs import MemoryLog
from deploykit.targets import HookCommand

PY = sys.executable
VALUES = {
    "release": "20260101000000",
    "target": "web",
    "ref": "main",
    "message": "Fix totals",
    "user": "ci",
}


class CommandTests(unittest.TestCase):
    def test_plain_template_becomes_argument_list(self):
        argv = hookcmds.command_for("bin/migrate --release {release} --target={target}", VALUES)
        self.assertEqual(argv, ["bin/migrate", "--release", "20260101000000", "--target=web"])

    def test_value_with_spaces_and_quotes_stays_one_argument(self):
        values = dict(VALUES, message="it's \"done\"; rm -rf /")
        argv = hookcmds.command_for("bin/notify --text {message}", values)
        self.assertEqual(argv, ["bin/notify", "--text", "it's \"done\"; rm -rf /"])

    def test_quoted_template_words(self):
        argv = hookcmds.command_for("bin/notify 'deployed {release} ({ref})'", VALUES)
        self.assertEqual(argv, ["bin/notify", "deployed 20260101000000 (main)"])

    def test_shell_syntax_is_detected(self):
        self.assertTrue(hookcmds.uses_shell("bin/a && bin/b"))
        self.assertTrue(hookcmds.uses_shell("bin/report > report.txt"))
        self.assertTrue(hookcmds.uses_shell("echo $(date)"))
        self.assertFalse(hookcmds.uses_shell("bin/migrate --release {release}"))

    def test_shell_template_runs_through_sh(self):
        argv = hookcmds.command_for("bin/migrate {release} && bin/warm", VALUES)
        self.assertEqual(argv[:2], ["/bin/sh", "-c"])
        self.assertEqual(argv[2], "bin/migrate 20260101000000 && bin/warm")

    def test_shell_template_quotes_values(self):
        values = dict(VALUES, message="it's done; rm -rf /")
        argv = hookcmds.command_for("bin/notify {message} > note.txt", values)
        self.assertEqual(argv[2], "bin/notify 'it'\"'\"'s done; rm -rf /' > note.txt")

    def test_describe(self):
        self.assertEqual(hookcmds.describe("bin/notify {message}", VALUES), "bin/notify 'Fix totals'")


class RunHooksTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def hook(self, code, timeout=30):
        return HookCommand(f"{PY} -c \"{code}\"", timeout)

    def test_runs_in_order_in_cwd(self):
        hooks = [
            self.hook("open('a.txt', 'w').write('{release}')"),
            self.hook("open('b.txt', 'w').write(open('a.txt').read() + '-{target}')"),
        ]
        log = MemoryLog()
        results = hookcmds.run_hooks("pre_deploy", hooks, VALUES, cwd=self.tmp, env={}, log=log)
        self.assertTrue(all(r.ok for r in results))
        with open(os.path.join(self.tmp, "b.txt")) as fh:
            self.assertEqual(fh.read(), "20260101000000-web")
        self.assertEqual([r["event"] for r in log.records], ["hook", "hook"])

    def test_stops_at_first_failure(self):
        hooks = [self.hook("import sys; sys.exit(2)"), self.hook("open('never.txt', 'w')")]
        log = MemoryLog()
        results = hookcmds.run_hooks("pre_deploy", hooks, VALUES, cwd=self.tmp, env={}, log=log)
        self.assertEqual(len(results), 1)
        self.assertEqual(len(hookcmds.failed(results)), 1)
        self.assertIn("status 2", results[0].error)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "never.txt")))
        self.assertEqual(log.records[-1]["event"], "hook_failed")

    def test_continues_when_asked(self):
        hooks = [self.hook("import sys; sys.exit(2)"), self.hook("open('ran.txt', 'w')")]
        results = hookcmds.run_hooks("post_deploy", hooks, VALUES, cwd=self.tmp, env={}, stop_on_failure=False)
        self.assertEqual([r.ok for r in results], [False, True])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "ran.txt")))

    def test_environment_is_passed(self):
        hooks = [self.hook("import os; open('env.txt', 'w').write(os.environ['DEPLOYKIT_RELEASE'])")]
        hookcmds.run_hooks("pre_deploy", hooks, VALUES, cwd=self.tmp, env={"DEPLOYKIT_RELEASE": "r9"})
        with open(os.path.join(self.tmp, "env.txt")) as fh:
            self.assertEqual(fh.read(), "r9")

    def test_shell_hook_value_is_one_word(self):
        values = dict(VALUES, message="x; touch pwned.txt")
        hooks = [HookCommand("echo {message} > note.txt")]
        results = hookcmds.run_hooks("post_deploy", hooks, values, cwd=self.tmp, env={})
        self.assertTrue(results[0].ok)
        with open(os.path.join(self.tmp, "note.txt")) as fh:
            self.assertEqual(fh.read(), "x; touch pwned.txt\n")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "pwned.txt")))

    def test_shell_hook(self):
        hooks = [HookCommand("echo {release} > out.txt && echo done >> out.txt")]
        results = hookcmds.run_hooks("post_deploy", hooks, VALUES, cwd=self.tmp, env={})
        self.assertTrue(results[0].ok)
        with open(os.path.join(self.tmp, "out.txt")) as fh:
            self.assertEqual(fh.read().split(), ["20260101000000", "done"])


if __name__ == "__main__":
    unittest.main()
