import sys
import unittest

from jobrunner.context import JobContext
from jobrunner.errors import JobDefinitionError, JobFailed
from jobrunner.shell import ShellTask


class ShellTests(unittest.TestCase):
    def ctx(self, **params):
        return JobContext(name="sh", run_id="r", params=params, timeout=10)

    def test_render_keeps_values_in_one_argument(self) -> None:
        task = ShellTask.from_string("tool --name {name} {mode}")
        self.assertEqual(task.render({"name": "a b; rm -rf /", "mode": "x"}), ["tool", "--name", "a b; rm -rf /", "x"])

    def test_missing_param(self) -> None:
        with self.assertRaises(JobFailed):
            ShellTask(["echo", "{nope}"]).render({})

    def test_runs_command(self) -> None:
        task = ShellTask([sys.executable, "-c", "print('hello {who}')"])
        self.assertEqual(task(self.ctx(who="you")), "hello you")

    def test_failure_and_missing_command(self) -> None:
        task = ShellTask([sys.executable, "-c", "import sys; sys.stderr.write('bad\\n'); sys.exit(3)"])
        with self.assertRaises(JobFailed) as ctx:
            task(self.ctx())
        self.assertIn("exit status 3: bad", str(ctx.exception))
        with self.assertRaises(JobFailed):
            ShellTask(["/nonexistent/tool-xyz"])(self.ctx())

    def test_bad_command_line(self) -> None:
        with self.assertRaises(JobDefinitionError):
            ShellTask.from_string("echo 'unterminated")
        with self.assertRaises(JobDefinitionError):
            ShellTask([])
