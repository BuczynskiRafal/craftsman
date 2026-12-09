import os
import sys
import tempfile
import unittest

from deploykit import shell
from deploykit.errors import CommandError

PY = sys.executable


class ShellTests(unittest.TestCase):
    def test_run_captures_output(self):
        result = shell.run([PY, "-c", "import sys; print('out'); print('err', file=sys.stderr)"])
        self.assertTrue(result.ok)
        self.assertIn("out", result.output)
        self.assertIn("err", result.output)

    def test_nonzero_raises_with_check(self):
        with self.assertRaises(CommandError) as ctx:
            shell.run([PY, "-c", "import sys; print('boom'); sys.exit(4)"])
        self.assertEqual(ctx.exception.returncode, 4)
        self.assertIn("boom", str(ctx.exception))

    def test_nonzero_without_check(self):
        result = shell.run([PY, "-c", "import sys; sys.exit(2)"], check=False)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.ok)

    def test_rejects_strings(self):
        with self.assertRaises(TypeError):
            shell.run("echo hi")

    def test_arguments_are_not_interpreted(self):
        result = shell.run([PY, "-c", "import sys; print(sys.argv[1])", "$(echo hi); rm -rf x"])
        self.assertEqual(result.output.strip(), "$(echo hi); rm -rf x")

    def test_missing_executable(self):
        with self.assertRaises(CommandError) as ctx:
            shell.run(["/nonexistent/deploykit-test-binary"])
        self.assertIsNone(ctx.exception.returncode)

    def test_env_and_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = shell.run(
                [PY, "-c", "import os; print(os.getcwd()); print(os.environ['DK_TEST'])"],
                cwd=tmp,
                env={"DK_TEST": 5},
            )
        lines = result.output.split()
        self.assertEqual(os.path.realpath(lines[0]), os.path.realpath(tmp))
        self.assertEqual(lines[1], "5")

    def test_timeout(self):
        with self.assertRaises(CommandError) as ctx:
            shell.run([PY, "-c", "import time; time.sleep(5)"], timeout=0.05)
        self.assertIn("timed out", str(ctx.exception))

    def test_quote_for_log(self):
        self.assertEqual(shell.quote_for_log(["echo", "a b", "c"]), "echo 'a b' c")


if __name__ == "__main__":
    unittest.main()
