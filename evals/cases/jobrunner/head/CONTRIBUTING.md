# Contributing to jobrunner

## Layout

`jobrunner/` is the library and the CLI, `tests/` the unittest suite (`python3 -m unittest`),
`docs/` the user documentation. Only the standard library is used; Python 3.10 is the oldest
supported version.

## Conventions

- **Time.** Never call `time.time()` or `time.sleep()` directly; take a `jobrunner.clock.Clock`.
  Tests use `FakeClock`, which never sleeps. Durations and intervals are float **seconds**
  everywhere (job timeouts, retry delays, `JobResult.duration`, timers in `Metrics`,
  configuration values).
- **Files that are read back** (state file, run records) are written with
  `fsutil.atomic_write_json` / `fsutil.atomic_write_text` only. `fsutil.write_json` is for exports
  a person reads (`run --output`, `history --export`).
- **Errors.** Library errors derive from `JobRunnerError` and map to CLI exit code 2. An exception
  of a job function never escapes the executor: it becomes a `FAILED` result with the error
  text. A strict hook failure (`HookError`) is the one exception that aborts a run.
- **Order.** Scheduling order is deterministic (priority, then declaration order). Results are
  returned in the order the jobs ran; reports and the run summary rely on that.
- **Logging.** Library modules log to `logging.getLogger("jobrunner.<module>")` and never
  configure logging; `cli.main` does.
- **Hooks** never see half-updated state: a job's result is recorded in the state before
  `job_success` / `job_failure` fires.
- **Threads.** Jobs run on the executor's worker threads. `StateFile`, `HookManager`, the
  built-in hooks and `FakeClock` lock themselves. `Metrics` does not: inside the executor every
  counter and timer update goes through `Executor._count` / `Executor._observe`, which hold
  `Executor._lock`. Never hold a lock while calling a job function or a hook.

## Tests

Every module has a test module. Tests must not sleep, must not use the network, and write files
only below a `tempfile.TemporaryDirectory()`. Tests of the executor run with one and with several
workers (`ParallelExecutorTests`); a test that needs two jobs to overlap uses a
`threading.Barrier` or `threading.Event` with a timeout, never a sleep.
