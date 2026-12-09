import os
from pathlib import Path

from jobrunner.config import MAX_WORKERS, Config, load_config, resolve_workers
from jobrunner.errors import ConfigError
from tests.helpers import TempDirCase


class ConfigTests(TempDirCase):
    def test_defaults_relative_to_cwd(self) -> None:
        config = load_config(cwd=self.tmp, env={})
        self.assertEqual(config.state_path, self.tmp / ".jobrunner/state.json")
        self.assertEqual(config.jobfile, self.tmp / "jobs.json")
        self.assertFalse(config.fail_fast)
        self.assertIsNone(config.event_log)
        self.assertEqual(config.workers, 4)
        self.assertEqual(config.checkpoint_interval, 2000)

    def test_file_and_env(self) -> None:
        self.write_json("conf/jobrunner.json", {"state_path": "st.json", "fail_fast": True, "keep_runs": 3,
                                                "event_log": "/var/log/jr.jsonl"})
        config = load_config(self.tmp / "conf" / "jobrunner.json", env={"JOBRUNNER_KEEP_RUNS": "7"}, cwd=self.tmp)
        self.assertEqual(config.state_path, (self.tmp / "conf").resolve() / "st.json")
        self.assertTrue(config.fail_fast)
        self.assertEqual(config.keep_runs, 7)
        self.assertEqual(config.event_log, Path("/var/log/jr.jsonl"))

    def test_found_in_cwd(self) -> None:
        self.write_json("jobrunner.json", {"strict_hooks": "yes"})
        self.assertTrue(load_config(cwd=self.tmp, env={}).strict_hooks)

    def test_errors(self) -> None:
        for data in ({"colour": 1}, {"keep_runs": "many"}, {"keep_runs": -1}, {"fail_fast": "maybe"}, []):
            path = self.write_json("bad.json", data)
            with self.subTest(data=data), self.assertRaises(ConfigError):
                load_config(path, env={}, cwd=self.tmp)
        with self.assertRaises(ConfigError):
            load_config(self.tmp / "none.json", env={}, cwd=self.tmp)

    def test_overrides_ignore_none(self) -> None:
        config = Config().with_overrides(fail_fast=None, keep_runs=2)
        self.assertEqual((config.fail_fast, config.keep_runs), (False, 2))

    def test_workers(self) -> None:
        self.write_json("jobrunner.json", {"workers": 8, "checkpoint_interval": 500})
        config = load_config(cwd=self.tmp, env={})
        self.assertEqual((config.workers, config.checkpoint_interval), (8, 500))
        self.assertEqual(load_config(cwd=self.tmp, env={"JOBRUNNER_WORKERS": "2"}).workers, 2)
        self.assertEqual(load_config(cwd=self.tmp, env={"JOBRUNNER_WORKERS": "0"}).workers, min(os.cpu_count() or 1, MAX_WORKERS))
        with self.assertRaises(ConfigError):
            load_config(cwd=self.tmp, env={"JOBRUNNER_WORKERS": "1000"})
        with self.assertRaises(ConfigError):
            load_config(cwd=self.tmp, env={"JOBRUNNER_WORKERS": "-2"})

    def test_resolve_workers(self) -> None:
        self.assertEqual(resolve_workers(3), 3)
        self.assertGreaterEqual(resolve_workers(0), 1)
        with self.assertRaises(ConfigError):
            resolve_workers(MAX_WORKERS + 1)
