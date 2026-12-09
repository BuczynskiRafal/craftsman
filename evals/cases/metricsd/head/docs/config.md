# Configuration

`metricsd --config FILE` reads a JSON object. Every key is optional. Durations are strings such
as `"15s"`, `"5m"`, `"1h30m"`, `"7d"` (a bare number is seconds); internally they are
milliseconds. Relative paths are relative to the configuration file.

| Key | Default | Meaning |
| :--- | :--- | :--- |
| `data` | `metrics.json` | data file |
| `tick` | `15s` | how often the daemon wakes up and recomputes rollups |
| `rollups` | `["5m", "1h"]` | rollup bucket widths |
| `retention.raw` | `7d` | raw points older than this are deleted |
| `retention.rollups` | `90d` | rollup rows older than this are deleted |
| `ingest.max_age` | none | reject samples older than this |
| `ingest.max_future` | `5m` | reject samples further in the future than this |
| `alerts.rules` | none | rules file (see `alerts/rules.py`) |
| `alerts.silences` | none | silences file, read again on every evaluation |
| `alerts.every` | `1m` | how often rules are evaluated |
| `alerts.output` | none | where notifications are appended |
| `save_every` | `1m` | how often the data file is written |

Retention runs once an hour.
