# Streaming pipeline, checkpoints and per-stage statistics

Our nightly exports have outgrown the pipeline: the orders export is 9 GB and the run needs more
memory than the batch hosts have, because every stage builds a full list of records before the next
one starts. When a run dies after two hours, it starts again from zero.

This PR makes the pipeline stream and lets long runs resume.

**Streaming**

- Every stage now takes an iterable of records and returns an iterator. `read_records()` yields the
  records of a file one at a time (the file is still opened eagerly, so a missing input fails
  before anything is written); `RecordSource` exposes the read position for the pipeline.
  `read_csv()`/`read_jsonl()` still return lists for callers that want the whole file.
- Transforms implement `process(record)` instead of `apply(records)`; `Transform.stream()` and
  `apply_transforms()` chain them lazily. `Transform.apply()` is kept and returns a list.
- Validation is available as `validate_stream()`; `validate_records()` is now a thin wrapper.
- Deduplication is a `Deduplicator` class: `keep="first"` streams with only the seen keys in
  memory, `keep="last"` holds one record per key until the input is exhausted.
- Writers accept any iterable, can write in place or append, and can flush every N records.
- New `ingestor/streams.py` with small helpers (`take`, `peek`, `chunked`, `drain`).

**Checkpoints and resume**

- New optional `checkpoint` section (`path`, `every`). The run saves a checkpoint every N written
  records; `ingestor run CONFIG --resume` skips the input records already processed and appends to
  the output and rejects files. `ingestor checkpoint CONFIG [--clear]` shows or removes it.

**Statistics and lookups**

- Each stage is wrapped by `PipelineStats.track()`; the run report gets a `stages` list (records
  out, errors, cumulative time) and prints it unless `--no-stages` is given.
- Lookup tables can be refreshed during long runs: `enrich.refresh_seconds` makes the enricher
  check the table file at most that often and re-read it when it changed.

Docs (`docs/configuration.md`, `CONTRIBUTING.md`) and tests are updated. Version 1.5.0.
