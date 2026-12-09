import io
import json
from pathlib import Path

from jobrunner import cli
from jobrunner.clock import FakeClock
from jobrunner.spec import load_jobfile
from tests.helpers import TempDirCase

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "etl.json"


class ExampleTests(TempDirCase):
    def test_example_jobfile_loads(self) -> None:
        graph = load_jobfile(EXAMPLE)
        self.assertEqual(graph.names()[-1], "publish")
        self.assertEqual(graph.get("join").deps, ("extract-orders", "extract-customers"))

    def test_example_runs(self) -> None:
        out = io.StringIO()
        code = cli.main(["-f", str(EXAMPLE), "run", "-q", "--workers", "2", "--output", "out.json"], out, io.StringIO(),
                        env={}, cwd=self.tmp, clock=FakeClock())
        self.assertEqual(code, 0, out.getvalue())
        published = json.loads((self.tmp / "out.json").read_text(encoding="utf-8"))
        self.assertEqual(published["regions"], 4)
        self.assertEqual(published["total"], sum(published["by_region"].values()))
