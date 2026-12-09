# Pipeline configuration

A pipeline is a JSON file. Relative paths are resolved against the directory of the file.

```json
{
  "input": {"path": "orders.csv", "format": "csv", "delimiter": ",", "on_error": "fail"},
  "schema": "orders.schema.json",
  "on_invalid": "reject",
  "transforms": [
    {"op": "strip", "fields": ["email"]},
    {"op": "lower", "fields": ["email"]},
    {"op": "fill_default", "defaults": {"qty": 1}}
  ],
  "dedup": {"keys": ["order_id"], "keep": "last"},
  "enrich": {"table": "customers.csv", "table_key": "id", "key": "customer_id",
             "fields": ["name", "tier"], "prefix": "customer_", "on_missing": "keep",
             "refresh_seconds": 300},
  "output": {"path": "out/orders.jsonl", "columns": "first"},
  "rejects": "out/rejects.jsonl",
  "report": {"path": "out/report.json", "sample": 5, "stages": true}
}
```

## Stages

The stages always run in this order; each keeps the order of its input. Records stream through
the stages one at a time, so memory use does not grow with the size of the input. Three settings
need the whole input before they can pass anything on and therefore hold it in memory:
`unique` schema fields, `dedup.keep: "last"` and `output.columns: "union"`.

1. **read** - `input.format` is guessed from the extension when omitted (`.csv`, `.tsv`,
   `.jsonl`, `.ndjson`, optionally `.gz`). `on_error: "fail"` stops the run at the first malformed
   line, `"skip"` logs and skips it.
2. **validate** - only with a `schema`. Valid records are converted to the field types; invalid
   ones go to `rejects` (`on_invalid: "reject"`) or stop the run (`"fail"`).
3. **transforms** - in the listed order; see `ingestor transforms` for the list.
4. **dedup** - `keys` names the key fields (all fields when omitted). `keep: "last"` (default)
   keeps the newest record of each key, `"first"` the oldest. `"first"` streams; `"last"` keeps one
   record per key in memory until the input is exhausted.
5. **enrich** - adds `fields` of the lookup table row whose `table_key` equals the record's `key`.
   `on_missing` is one of `keep`, `null`, `drop`, `fail`. With `refresh_seconds`, the table file is
   checked at most that often during the run and re-read when it changed.
6. **write** - `output.columns` applies to CSV output: `"first"` uses the fields of the first
   record, `"union"` every field of any record, or give an explicit list.

## Report

`report.path` receives the run report as JSON; `report.sample` adds the first N output records to
it. `ingestor run CONFIG --report PATH` overrides the path. The report is also written when the run
fails; `error` then holds the message.

`report.stages` (on by default, `--no-stages` turns it off) adds per-stage statistics: the records
each stage passed on, errors, and the time spent in the stage and everything upstream of it, in
milliseconds.

## Checkpoints and resuming

```json
"checkpoint": {"path": "out/orders.checkpoint", "every": 10000}
```

With a `checkpoint` section the run saves a checkpoint file every `checkpoint.every` written
records (`--checkpoint-every N` overrides it). The output and rejects files are then written in
place instead of through a temporary file, so that what a checkpoint refers to is on disk.

If the run stops, `ingestor run CONFIG --resume` cuts the output and rejects files back to their
size at the checkpoint, skips the input records that were already processed and appends to the
output and rejects files. Without a checkpoint file, `--resume` simply
starts from the beginning. A run that finishes removes the checkpoint; a run without `--resume`
ignores and removes an old one. `ingestor checkpoint CONFIG` shows the checkpoint and
`--clear` removes it.

A checkpoint cannot be combined with a `dedup` section or with `unique` schema fields, because the
keys seen before a checkpoint are not saved in it, nor with `output.columns: "union"`, which writes
nothing before the whole input has been read.

## Exit codes

`ingestor run` exits with 0 on success and 2 when the run failed. Without a checkpoint nothing is
written then; with one, the output written up to the last checkpoint stays for `--resume`.
