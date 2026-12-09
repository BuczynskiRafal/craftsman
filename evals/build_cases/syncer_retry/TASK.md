# Retry transient failures during sync

On flaky networks a single dropped connection or a busy server aborts the whole sync and users
have to run it again by hand. The client should retry transient failures itself, with exponential
backoff, and give up when a sync has run out of time.

Add `RetryPolicy` (exported from `syncer`) and a new keyword argument
`SyncClient(transport, ..., retry=RetryPolicy(...))`:

- `RetryPolicy(max_attempts=3, base_delay_ms=200, max_delay_ms=5000, multiplier=2.0, deadline_ms=None)`.
  Invalid values (`max_attempts < 1`, negative delays, `multiplier < 1`, `deadline_ms <= 0`)
  raise `ConfigError`.
- `max_attempts` counts every attempt, the first one included. The backoff before retry number n
  (n = 1, 2, ...) is `min(max_delay_ms, base_delay_ms * multiplier ** (n - 1))`; no jitter.
- When an operation still fails after its last attempt, its last error is raised, as today.
- `deadline_ms` is a time budget for one whole `sync()` call (the helpers such as `upload()` are
  one-operation syncs). When the budget runs out the client stops and raises `DeadlineExceeded`
  (new, a subclass of `SyncError`, exported from `syncer`). `None` means no budget.
- `retry=None` (the default) keeps today's behaviour: nothing is retried.

Follow the project's existing conventions and add tests for the feature.
