# Changelog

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
