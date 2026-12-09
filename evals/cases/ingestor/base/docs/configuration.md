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
             "fields": ["name", "tier"], "prefix": "customer_", "on_missing": "keep"},
  "output": {"path": "out/orders.jsonl", "columns": "first"},
  "rejects": "out/rejects.jsonl",
  "report": {"path": "out/report.json", "sample": 5}
}
```

## Stages

The stages always run in this order; each keeps the order of its input.

1. **read** - `input.format` is guessed from the extension when omitted (`.csv`, `.tsv`,
   `.jsonl`, `.ndjson`, optionally `.gz`). `on_error: "fail"` stops the run at the first malformed
   line, `"skip"` logs and skips it.
2. **validate** - only with a `schema`. Valid records are converted to the field types; invalid
   ones go to `rejects` (`on_invalid: "reject"`) or stop the run (`"fail"`).
3. **transforms** - in the listed order; see `ingestor transforms` for the list.
4. **dedup** - `keys` names the key fields (all fields when omitted). `keep: "last"` (default)
   keeps the newest record of each key, `"first"` the oldest.
5. **enrich** - adds `fields` of the lookup table row whose `table_key` equals the record's `key`.
   `on_missing` is one of `keep`, `null`, `drop`, `fail`.
6. **write** - `output.columns` applies to CSV output: `"first"` uses the fields of the first
   record, `"union"` every field of any record, or give an explicit list.

## Report

`report.path` receives the run report as JSON; `report.sample` adds the first N output records to
it. `ingestor run CONFIG --report PATH` overrides the path.

## Exit codes

`ingestor run` exits with 0 on success and 2 when the run failed; nothing is written then.
