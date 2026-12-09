# Architecture

```
cli ──> Runner ──> selection ──> Graph
          │
          ├──> RunLock (one run per state file)
          ├──> SequentialExecutor ──> job functions (JobContext)
          │        ├──> RetryPolicy (backoff)
          │        ├──> HookManager ──> ProgressPrinter, EventLog, user hooks
          │        ├──> Metrics
          │        └──> StateFile (in memory)
          ├──> StateFile.save()          (atomic)
          ├──> summarize() ──> RunSummary
          └──> ResultStore.save_run()    (atomic)
```

## A run

1. The runner selects the jobs (names, tags, `--only`, `--resume`) and builds a subgraph.
   Dependencies outside the subgraph that succeeded in the state count as satisfied.
2. It takes the run lock and creates the executor.
3. The executor walks the jobs in topological order. A job whose dependency did not succeed is
   skipped; with fail fast, everything after the first failure is cancelled. Each attempt of a
   job gets a fresh `JobContext`; failed attempts are retried after `RetryPolicy.delay_for(n)`
   seconds.
4. After every job the executor records the result in the state. The runner saves the state at
   the end of the run (also when the run is aborted by a strict hook).
5. The summary is computed from the results and the run is stored.

## Plan

`jobrunner plan` groups the selected jobs in waves with `Graph.ready`: every job of a wave only
depends on jobs of earlier waves. A job that waits for a dependency that is neither selected nor
done makes the plan fail with `BlockedError`.
