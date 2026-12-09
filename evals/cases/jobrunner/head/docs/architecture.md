# Architecture

```
cli ──> Runner ──> selection ──> Graph
          │
          ├──> RunLock (one run per state file)
          ├──> Executor ──> ThreadPoolExecutor ──> job functions (JobContext)
          │        ├──> RetryPolicy (backoff, in the worker)
          │        ├──> HookManager ──> ProgressPrinter, EventLog, user hooks
          │        ├──> Metrics (under Executor._lock)
          │        └──> StateFile (in memory, checkpointed during the run)
          ├──> StateFile.save()          (atomic)
          ├──> summarize() ──> RunSummary
          └──> ResultStore.save_run()    (atomic)
```

## A run

1. The runner selects the jobs (names, tags, `--only`, `--resume`) and builds a subgraph.
   Dependencies outside the subgraph that succeeded in the state count as satisfied. Jobs that
   an interrupted run left `running` in the state are run again.
2. It takes the run lock and creates the executor with `workers` threads (never more than the
   number of jobs).
3. The scheduler loop asks `Graph.ready` for the jobs whose dependencies are settled, skips
   those whose dependency did not succeed and submits the others to the pool. It then waits for
   any running job to finish and repeats. With fail fast, the first failure cancels every job
   that has not started; running jobs finish (`JobContext.should_stop()` tells them the run is
   stopping).
4. A worker runs all attempts of its job: it marks the job `running` in the state, calls the job
   function with a fresh `JobContext` per attempt and sleeps `RetryPolicy.delay_for(n)` seconds
   between attempts. It records the result in the state, then fires the job's hooks.
5. When a job finishes and `checkpoint_interval` has passed since the last checkpoint, the
   scheduler writes the state with `in_progress: true`, so that `--resume` after a crash or a
   kill only repeats the unfinished jobs. The runner saves the
   final state when the run ends (also when it is aborted by a strict hook).
6. The summary is computed from the results and the run is stored.

## Plan

`jobrunner plan` groups the selected jobs in waves with `Graph.ready`: every job of a wave only
depends on jobs of earlier waves. A job that waits for a dependency that is neither selected nor
done makes the plan fail with `BlockedError`.
