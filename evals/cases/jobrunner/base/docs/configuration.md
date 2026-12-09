# Configuration

`jobrunner.json` in the working directory (or the file given with `-c`) may set:

| key | default | meaning |
| --- | --- | --- |
| `jobfile` | `jobs.json` | the jobfile |
| `state_path` | `.jobrunner/state.json` | the state file |
| `store_dir` | `.jobrunner/runs` | directory of run records |
| `lock_path` | `.jobrunner/run.lock` | the run lock |
| `event_log` | none | JSON-lines event log (see `notify.EventLog`) |
| `fail_fast` | `false` | stop at the first failed job |
| `strict_hooks` | `false` | a failing hook aborts the run |
| `keep_runs` | `50` | run records to keep (0 keeps all) |
| `lock_stale_after` | `21600` | seconds after which a lock is considered abandoned |

Relative paths are relative to the configuration file. Environment variables override the file:
`JOBRUNNER_JOBFILE`, `JOBRUNNER_STATE`, `JOBRUNNER_STORE`, `JOBRUNNER_FAIL_FAST`,
`JOBRUNNER_STRICT_HOOKS`, `JOBRUNNER_KEEP_RUNS`. Command line options override both.
