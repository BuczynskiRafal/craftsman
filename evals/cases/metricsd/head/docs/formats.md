# Formats

## Timestamps

metricsd stores every timestamp as an integer number of milliseconds since the Unix epoch (UTC)
and writes them that way in every format. On input a timestamp may be:

- a number: below 10^11 it is seconds (what metricsd wrote before 0.10), otherwise milliseconds;
- ISO 8601: `2024-03-01T12:00:00Z`, `2024-03-01 12:00:00.250+01:00`, `2024-03-01T12:00`,
  `2024-03-01`. Without an offset the time is UTC.

Times shown to people are ISO 8601 in UTC: `2024-03-01T12:00:00Z`.

## Line protocol (input)

    name{label="value",...} value [timestamp]

One sample per line. The label set and the timestamp are optional (see "Timestamps"; inside a
line it cannot contain spaces). A sample without a timestamp is stamped with the time it is
ingested. Lines starting with `#` are comments.

## JSON lines (`--format jsonl`)

One object per line, keys sorted.

- Point: `{"labels": {"host": "a"}, "name": "cpu", "ts": 1709294400000, "value": 0.5}`
- Rollup row (`export --rollup 5m`): `{"count": 5, "labels": {...}, "last": 0.4, "max": 0.9,
  "min": 0.1, "name": "cpu", "sum": 2.5, "ts": 1709294400000, "width": 300000}`

`ts` and `width` are milliseconds. `ingest --format jsonl` reads point lines back, including files
exported by older versions (seconds).

## Text exposition (`--format prom`)

    # TYPE cpu gauge
    cpu{host="a"} 0.5 1709294400000

One `# TYPE` line per metric name. The timestamp is an integer number of milliseconds, as in the
Prometheus text format. `ingest --format prom` reads it back.

Rollups (`export --rollup 5m --format prom`) are written as one gauge per statistic, named
`<metric>:<stat>_<width>`:

    # TYPE cpu:avg_5m gauge
    cpu:avg_5m{host="a"} 0.5 <timestamp>

The statistics are `avg`, `min`, `max` and `count`.

## Rollup timestamps

Every rollup point, in every format, is stamped with the start of its bucket, so that the rows of
one bucket carry the same timestamp whichever format they were exported in (the dashboards join
JSON and text exports on it).
