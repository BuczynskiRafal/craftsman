# Contributing to metricsd

## Layout

| Module | Role |
| :--- | :--- |
| `timeutil`, `clock` | parsing/formatting of times and durations; the injectable clock |
| `labels`, `model`, `validation` | label sets, series keys, samples |
| `lineproto`, `ingest` | the line protocol and the ingest path |
| `store`, `persist` | the in-memory series store and its data file |
| `buckets`, `aggregate`, `stats`, `rollup`, `retention` | time buckets, aggregations, rollups, expiry |
| `query/` | query language: parser, engine, range functions |
| `alerts/` | rules, pending/firing state, silences, notifications |
| `exporters/` | JSON lines and text exposition |
| `scheduler`, `config`, `cli`, `report`, `fmt` | the daemon loop and the command line |

## Time

- A timestamp is a `float` number of **seconds** since the Unix epoch. A duration is a `float`
  number of seconds. Parse durations with `timeutil.parse_duration` and timestamps with
  `timeutil.parse_timestamp`; never hand-roll a conversion.
- Text shown to people (`report`, notifications, `rollup`) uses `timeutil.format_timestamp`.
- Nobody calls `time.time()` except `clock.SystemClock`. Code that needs the current time takes a
  `Clock`; tests use `ManualClock` and never sleep.

## Buckets

A bucket of width `w` covers `[start, start + w)`, where `start` is a multiple of `w` since the
epoch. Use the helpers in `buckets.py`; do not compute bucket boundaries inline. Rollup rows, and
every exported rollup point, are stamped with the **start** of their bucket.

## Ownership of point lists

`SeriesStore` never hands out its internal lists. `range()` and `dump()` return fresh lists that
belong to the caller, who may keep, sort or modify them. Several readers rely on this to avoid a
second copy: `stats.py` sorts the list it is given in place, and the query functions pass their
window straight to it.

## Errors

- User errors raise a subclass of `errors.MetricsError`; the CLI turns them into `error: ...` and
  exit status 2. Any other exception is a bug.
- Parsers (`parse_timestamp`, `parse_duration`, `parse_labels`, `parse_line`, `parse_query`) raise
  `ParseError` on bad input and never a bare `ValueError`: callers such as the silences loader
  catch `ParseError` to skip one bad entry.

## Concurrency

The store and the rollup store are shared between the ingest path, the scheduler and queries.
Every public method takes the object's lock. A read-modify-write of a series goes through a store
method, never through `range()` followed by writes.

## Tests

`python3 -m unittest` from the repository root. Inject clocks; no test may sleep or touch the
network. Every module has a `tests/test_<module>.py`.
