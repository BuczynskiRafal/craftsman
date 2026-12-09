# Running jobs in parallel

`jobrunner run` runs up to `workers` jobs at the same time (default 4):

```
jobrunner run --workers 8          # eight at a time
jobrunner run --workers 1          # one after the other
jobrunner run --workers 0          # one per CPU
```

A job starts as soon as all its dependencies succeeded and a worker is free. Among jobs that are
ready at the same time, the one with the higher `priority` starts first, then the one declared
first in the jobfile. Jobs that run at the same time can finish in any order.

## What a job function must take care of

- Job functions of independent jobs can run at the same time, in the same process. A function
  that writes a shared file or a module-level variable must protect it itself.
- `ctx.upstream` holds the outputs of the dependencies as they were returned, not copies:
  dependents of the same job that run at the same time see the same objects. Treat them as
  read-only.
- A job that waits for a retry keeps its worker while it sleeps. Give flaky jobs a bounded
  `max_delay`.
- With `--fail-fast`, jobs that are already running finish; long jobs can check
  `ctx.should_stop()` and return early.

## Hooks

Job hooks (`job_start`, `job_success`, `job_failure`, `job_retry`) are called on the worker
thread of the job, so the same handler can run in several threads at once. `run_start`,
`run_end` and `job_skip` are called on the thread that runs the scheduler. The built-in
`ProgressPrinter` and `EventLog` lock their output.

## Crashes and `--resume`

While a run is in progress the state file is rewritten whenever a job finishes, at most every
`checkpoint_interval` (see configuration.md), with `"in_progress": true` and every job that is running marked `running`.
After a crash or a kill, `jobrunner status` shows how far the run got, and `jobrunner run
--resume` leaves out the jobs that succeeded and runs the others again, including the
interrupted ones.
