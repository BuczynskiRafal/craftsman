# Formats

## Line protocol (input)

    name{label="value",...} value [timestamp]

One sample per line. The label set and the timestamp are optional; the timestamp is a number of
seconds since the epoch. A sample without a timestamp is stamped with the time it is ingested.
Lines starting with `#` are comments.

## JSON lines (`--format jsonl`)

One object per line, keys sorted.

- Point: `{"labels": {"host": "a"}, "name": "cpu", "ts": 1709294400.0, "value": 0.5}`
- Rollup row (`export --rollup 5m`): `{"count": 5, "labels": {...}, "last": 0.4, "max": 0.9,
  "min": 0.1, "name": "cpu", "sum": 2.5, "ts": 1709294400.0, "width": 300.0}`

`ts` is seconds since the epoch. `ingest --format jsonl` reads point lines back.

## Text exposition (`--format prom`)

    # TYPE cpu gauge
    cpu{host="a"} 0.5 1709294400000

One `# TYPE` line per metric name. The timestamp is an integer number of **milliseconds**, as in
the Prometheus text format; metricsd converts it from and to seconds. `ingest --format prom` reads
it back. Rollups cannot be exported in this format yet.

## Rollup timestamps

Every rollup point, in every format, is stamped with the start of its bucket, so that the rows of
one bucket carry the same timestamp whichever format they were exported in (the dashboards join
JSON and text exports on it).
