# Run jobs in parallel (concurrent executor, checkpoints, `--workers`)

Our nightly jobfiles have grown to 60+ jobs and most of them are independent extracts and
uploads, yet `SequentialExecutor` runs them one after the other, so a night takes hours. This PR
replaces it with a thread-pool based `Executor` that runs every job as soon as its dependencies
succeeded and a worker is free.

**Executor**

- `Executor(graph, *, hooks, metrics, state, clock, workers, fail_fast, checkpoint_interval)`
  (keyword-only now). The scheduler loop runs on the caller's thread, asks `Graph.ready()` for the
  jobs that can start, submits them to a `ThreadPoolExecutor` and collects results from the
  futures as they finish. Skipping of dependents and fail fast work as before; with fail fast,
  jobs that are already running finish and `JobContext.should_stop()` lets them return early.
- A worker runs all attempts of its job, including the backoff sleeps.
- Shared state of a run (outcomes, outputs, metrics) lives behind `Executor._lock`; `StateFile`,
  `HookManager`, `ProgressPrinter`, `EventLog` and `FakeClock` got locks of their own.
- Job hooks now fire on the worker thread of the job; `run_start`/`run_end`/`job_skip` stay on
  the scheduler thread. Results and event log records carry the worker name.
- `Graph.ready()` takes the jobs that are already running and leaves them out.

**Checkpoints**

The state file used to be written only at the end of a run, so a crash or a kill lost the whole
night. The executor now checkpoints the state whenever a job finishes, at most every
`checkpoint_interval`; jobs in flight are marked with the new `running` status and the file gets `in_progress: true`.
`run --resume` re-runs interrupted jobs, `run` names them, and `status` says when the last run
did not finish.

**Configuration and CLI**

- `run --workers N` / `-w N`, `workers` in `jobrunner.json`, `JOBRUNNER_WORKERS` (default 4,
  0 = one per CPU, at most 64). The runner never starts more workers than there are jobs.
- `checkpoint_interval` in `jobrunner.json`, see `docs/configuration.md`.

Docs (`docs/architecture.md`, new `docs/concurrency.md`, `docs/configuration.md`,
CONTRIBUTING.md, CHANGELOG) are updated. Tests: the executor suite runs with one and with four
workers, plus new tests for concurrency, checkpoints, thread-safe hooks/state/clock and the new
options. `python3 -m unittest` is green on 3.10-3.13.
