import os

from deploykit import artifacts, fsutil
from deploykit.context import DeployOptions, context_for
from deploykit.errors import ArtifactError, CommandError
from deploykit.logs import MemoryLog

from .support import FAIL_COMMAND, PYTHON, TargetFixture


class ArtifactTests(TargetFixture):
    def ctx(self, target, log=None, options=None):
        return context_for(target, clock=self.clock, log=log or MemoryLog(self.clock), user="ci", options=options)

    def test_collect_respects_excludes(self):
        target = self.make_target()
        stage = os.path.join(self.tmp, "stage")
        artifact = artifacts.build_artifact(self.ctx(target), stage)
        self.assertEqual(
            fsutil.list_files(stage), ["app.py", "config/settings.json", "static/style.css", "uploads/readme.txt"]
        )
        self.assertEqual(artifact.files, 4)
        self.assertEqual(len(artifact.digest), 64)
        self.assertGreater(artifact.size, 0)
        self.assertEqual(artifact.summary()["files"], 4)

    def test_build_command_runs_in_source(self):
        script = "open('generated.txt', 'w').write('built')"
        target = self.make_target(build=[PYTHON, "-c", script])
        log = MemoryLog(self.clock)
        stage = os.path.join(self.tmp, "stage")
        artifacts.build_artifact(self.ctx(target, log), stage)
        self.assertEqual(self.read(stage, "generated.txt"), "built")
        self.assertEqual(log.records[0]["event"], "build")

    def test_build_command_gets_deploykit_environment(self):
        script = (
            "import os; open('env.txt', 'w').write("
            "os.environ['DEPLOYKIT_TARGET'] + ' ' + os.environ['DEPLOYKIT_RELEASE'] + ' ' + os.environ['DEPLOYKIT_REF'])"
        )
        target = self.make_target(build=[PYTHON, "-c", script])
        stage = os.path.join(self.tmp, "stage")
        ctx = self.ctx(target, options=DeployOptions(ref="main"))
        artifacts.build_artifact(ctx, stage, "20260101000000")
        self.assertEqual(self.read(stage, "env.txt"), "web 20260101000000 main")

    def test_failing_build(self):
        target = self.make_target(build=FAIL_COMMAND)
        with self.assertRaises(CommandError):
            artifacts.build_artifact(self.ctx(target), os.path.join(self.tmp, "stage"))

    def test_everything_excluded(self):
        target = self.make_target(exclude=["*"])
        with self.assertRaises(ArtifactError):
            artifacts.build_artifact(self.ctx(target), os.path.join(self.tmp, "stage"))
