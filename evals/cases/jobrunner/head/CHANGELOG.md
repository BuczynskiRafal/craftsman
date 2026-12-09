# Changelog

## 1.7.0

- Jobs run in parallel: the sequential executor is replaced by `Executor`, which runs up to
  `workers` jobs at the same time on a thread pool (`run --workers N`, `workers` in the
  configuration, `JOBRUNNER_WORKERS`; default 4, 0 for one per CPU).
- The state is checkpointed during a run (`checkpoint_interval`), so `--resume` after a crash or
  a kill repeats only the jobs that had not finished. `status` says when the last run did not
  finish, and `run` names the jobs that were interrupted.
- Job hooks fire on the worker thread of the job; `HookManager`, `ProgressPrinter` and `EventLog`
  are thread-safe. Results and event log records name the worker.
- `JobContext.should_stop()` tells a long job that the run is stopping (fail fast).
- `Graph.ready()` takes the running jobs and leaves them out.

## 1.6.0

- `jobrunner plan` shows the waves of a run without running anything; a job that waits for a
  dependency that is neither selected nor done is reported as blocked.
- `history --export FILE` writes the results of a job as JSON.
- `EventLog` hook (`event_log` in the configuration) for dashboards.
- Run records count failed attempts by exception type (`errors.TimeoutError`, ...).

## 1.5.0

- `--resume` leaves out the jobs that succeeded in the last run.
- Dependencies outside the selection that succeeded earlier count as satisfied.
- The state file is written atomically.

## 1.4.0

- Retry policies with exponential backoff (`retry` in the jobfile, `defaults.retry`).
- `job_retry` hook event.

## 1.3.0

- `shell` jobs: commands are split once and never run through a shell; `{param}` placeholders.
- `--fail-fast`.

## 1.2.0

- Result store with one record per run, `jobrunner show`, `keep_runs`.
- `jobrunner history` with success rate and mean duration; `--flaky`.

## 1.1.0

- Strict hooks (`--strict-hooks`).
- The run lock; stale locks are taken over after `lock_stale_after` seconds.

## 1.0.0

- First release: jobfile, dependency graph, sequential executor, state file, hooks, CLI.
