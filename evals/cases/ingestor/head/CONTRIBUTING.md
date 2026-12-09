# Contributing to ingestor

ingestor is a small ETL library: it reads CSV and JSON-lines files, validates them against a schema,
applies transforms, removes duplicates, enriches records from a lookup table and writes the result.
It uses the Python standard library only and must run on Python 3.10.

## Running the tests

    python3 -B -m unittest

The suite must stay under a few seconds. Never sleep in tests: every component that looks at time
takes a `clock` argument.

## Conventions

- **Records** are plain `dict` objects mapping field names to values. Helpers that work on records
  live in `ingestor/record.py`; use them instead of re-implementing lookups.
- **Missing values.** A field is *missing* when its key is absent or its value is `None`. Empty
  strings, `0`, `0.0` and `False` are real values and must survive every stage. Use
  `record.is_missing()` whenever you need to make that decision.
- **Errors.** Everything a caller is expected to handle derives from `ingestor.errors.IngestError`.
  Library code never prints and never calls `sys.exit`; the CLI maps `IngestError` to exit code 2.
  Library code does not catch an `IngestError` it cannot handle; it lets it reach the caller.
- **Files.** Output files are written through `fsutil.atomic_writer`, so a failed run never
  leaves a half-written file behind. The one exception are checkpointed runs, whose output must be
  on disk while the run is going (see "Checkpoints" in `docs/configuration.md`).
- **Streams.** Stages take an iterable of records and return an iterator; a stream can be consumed
  only once. Use the helpers in `ingestor/streams.py` when you need to look at the start of one.
- **Order.** Input order is meaningful: exports are appended over time, so a later record is
  newer than an earlier one with the same key. Stages keep the order of their input.
- **Line numbers** in error messages are 1-based physical line numbers of the input file.
- **Durations** are stored and reported in milliseconds (`*_ms` fields).

## Layout

| Module | Purpose |
| :--- | :--- |
| `readers/` | CSV and JSON-lines readers, format detection |
| `schema.py`, `types.py`, `validate.py` | schema definition, value conversion, validation |
| `transforms/` | the transform registry and built-in transforms |
| `dedup.py`, `hashing.py` | duplicate removal and record fingerprints |
| `lookup.py`, `cache.py`, `enrich.py` | lookup tables and enrichment |
| `writers/`, `fsutil.py` | CSV and JSON-lines writers, atomic files |
| `pipeline.py`, `config.py`, `report.py` | the configured pipeline and its run report |
| `stats.py`, `checkpoint.py`, `streams.py` | per-stage statistics, resumable runs, stream helpers |
| `merge.py`, `profile.py`, `jobs.py` | snapshot merge, data profiling, batch jobs |
| `cli.py` | the `ingestor` command line |
