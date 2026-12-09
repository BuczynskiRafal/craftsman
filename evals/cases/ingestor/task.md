# Streaming pipeline, checkpoints and per-stage statistics

Our nightly exports have outgrown the pipeline: the orders export is 9 GB and the run needs more
memory than the batch hosts have, because every stage builds a full list of records before the next
one starts. When a run dies after two hours, it starts again from zero.

This PR makes the pipeline stream and lets long runs resume.

**Streaming**

- Every stage now takes an iterable of records and returns an iterator. Input goes through the new
  `RecordSource`, which reads a file one record at a time and exposes the read position for the
  pipeline; the file is still opened eagerly, so a missing input fails before anything is written.
  `read_records()` is built on it. `read_csv()`/`read_jsonl()` still return lists.
- Transforms implement `process(record)` instead of `apply(records)`; `Transform.stream()` and
  `apply_transforms()` chain them lazily. `Transform.apply()` is kept and returns a list. The
  numeric transforms no longer crash on blank CSV cells.
- Validation is available as `validate_stream()`; `validate_records()` is now a thin wrapper.
- Deduplication is a `Deduplicator` class: `keep="first"` streams with only the seen keys in
  memory, `keep="last"` holds one record per key until the input is exhausted.
- Writers accept any iterable, can write in place or append, and can flush every N records.
- New `ingestor/streams.py` with small helpers (`take`, `peek`, `chunked`, `drain`).

**Checkpoints and resume**

- New optional `checkpoint` section (`path`, `every`). The run saves a checkpoint every N written
  records; `ingestor run CONFIG --resume` skips the input records already processed and appends to
  the output and rejects files. `ingestor checkpoint CONFIG [--clear]` shows or removes it.

**Statistics, reports and lookups**

- Each stage is wrapped by `PipelineStats.track()`; the run report gets a `stages` list (records
  out, errors, cumulative time) and prints it unless `--no-stages` is given.
- A run that fails still returns and writes its report, with `error` set and the failing stage
  marked in the statistics, so monitoring can see how far it got. `ingestor run` exits with 2 then.
- Lookup tables can be refreshed during long runs: with `enrich.refresh_seconds` the table checks
  its file at most that often and re-reads it when it changed.

Docs (`docs/configuration.md`, `CONTRIBUTING.md`) and tests are updated. Version 1.5.0.
