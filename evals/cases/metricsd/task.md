# Millisecond UTC timestamps everywhere, and a `downsample` command

Until now metricsd has used float seconds for timestamps and durations, and has read and shown
dates in the local time zone of the machine. That has bitten us twice: exports from the EU and US
collectors disagreed on bucket boundaries around DST, and float seconds made bucket
boundaries depend on floating-point rounding. Prometheus and most of our consumers
already speak integer milliseconds.

This PR moves the whole code base to **integer milliseconds since the epoch, UTC**:

- `timeutil`: `parse_timestamp` returns ms and understands ISO 8601 with `Z` or an offset;
  `parse_duration` returns ms; `format_timestamp` prints ISO 8601 UTC (`...Z`). Numbers below
  10^11 are still read as seconds, so old data files, silences and scripts keep working.
- `clock`: `Clock.now_ms()`; `ManualClock` counts in ms.
- Store, ingest, line protocol, buckets, rollups, retention job, query engine, alerts, exporters,
  config, scheduler and CLI are converted. Config fields that hold durations get an `_ms` suffix.
  `rate()` still answers per second.
- Data files are written as version 2 (ms); version 1 files are converted on load.
- `RollupRow` now carries `start` and `end` instead of `start` and `width` (`width` is a property).
- The store keeps the timestamps of a series in their own list for bisection, and gets
  `rewrite_before()` for atomic in-place rewrites.
- `export --rollup` now also works with `--format prom` (one gauge per statistic,
  `cpu:avg_5m`, ...).
- The alert evaluator and `metricsd query` evaluate all their expressions at one instant through
  the new `QueryEngine.run_many()`, which reads each series window from the store once instead of
  once per rule.

New command:

    metricsd downsample --older-than 30d --width 1h [--agg avg] [--name cpu] [--dry-run]

It replaces the raw points of every whole bucket older than the cutoff by one point per bucket,
stamped with the bucket start. The bucket that contains the cutoff is left alone.

Docs (`CONTRIBUTING.md`, `docs/formats.md`, `docs/config.md`) are updated, and the tests are
converted to ms (`tests/helpers.py` has `SECOND`, `MINUTE`, ... constants); new tests cover
downsampling, v1 data files, ISO parsing and the text rollup export.
