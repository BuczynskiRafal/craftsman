from jobrunner.errors import CycleError, JobDefinitionError
from jobrunner.shell import ShellTask
from jobrunner.spec import graph_from_dict, load_jobfile, resolve_callable
from tests import helpers
from tests.helpers import TempDirCase


class SpecTests(TempDirCase):
    def test_load_jobfile(self) -> None:
        path = self.write_json(
            "jobs.json",
            {
                "defaults": {"retry": {"attempts": 2, "delay": 5}},
                "jobs": [
                    {"name": "fetch", "call": "tests.helpers:fn_ok", "tags": ["io"]},
                    {"name": "build", "shell": "echo {version}", "deps": ["fetch"], "params": {"version": "1.4"},
                     "retry": {"attempts": 4}, "timeout": 30, "priority": 2, "cwd": "sub"},
                ],
            },
        )
        graph = load_jobfile(path)
        self.assertEqual(graph.names(), ["fetch", "build"])
        fetch, build = graph.get("fetch"), graph.get("build")
        self.assertIs(fetch.func, helpers.fn_ok)
        self.assertEqual(fetch.retry.max_attempts, 2)
        self.assertEqual((build.retry.max_attempts, build.retry.base_delay), (4, 5.0))
        self.assertIsInstance(build.func, ShellTask)
        self.assertEqual(build.func.cwd, str((self.tmp / "sub").resolve()))
        self.assertEqual(build.timeout, 30.0)
        self.assertEqual(build.priority, 2)

    def test_errors(self) -> None:
        bad = [
            {"jobs": "nope"},
            {"jobs": [{"name": "a"}]},
            {"jobs": [{"name": "a", "call": "x:y", "shell": "ls"}]},
            {"jobs": [{"name": "a", "call": "tests.helpers:fn_ok", "colour": "red"}]},
            {"jobs": [{"name": "a", "call": "tests.helpers:fn_ok", "deps": "b"}]},
            {"jobs": [{"name": "a", "call": "tests.helpers:fn_ok", "deps": ["b"]}]},
        ]
        for data in bad:
            with self.subTest(data=data), self.assertRaises(JobDefinitionError):
                graph_from_dict(data)

    def test_cycle(self) -> None:
        data = {"jobs": [
            {"name": "a", "call": "tests.helpers:fn_ok", "deps": ["b"]},
            {"name": "b", "call": "tests.helpers:fn_ok", "deps": ["a"]},
        ]}
        with self.assertRaises(CycleError):
            graph_from_dict(data)

    def test_missing_and_invalid_file(self) -> None:
        with self.assertRaises(JobDefinitionError):
            load_jobfile(self.tmp / "none.json")
        bad = self.tmp / "bad.json"
        bad.write_text("{", encoding="utf-8")
        with self.assertRaises(JobDefinitionError):
            load_jobfile(bad)

    def test_resolve_callable(self) -> None:
        self.assertIs(resolve_callable("tests.helpers:fn_fail"), helpers.fn_fail)
        for ref in ("tests.helpers", "no_such_module_x:f", "tests.helpers:nothing", "tests.helpers:Calls.log"):
            with self.subTest(ref=ref), self.assertRaises(JobDefinitionError):
                resolve_callable(ref)
