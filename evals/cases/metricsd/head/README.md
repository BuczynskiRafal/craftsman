# metricsd

A small metrics collection daemon and library: ingest samples, roll them up into time buckets,
expire old data, evaluate alert rules and export to JSON lines or Prometheus-style text.

```bash
metricsd ingest samples.txt
metricsd query 'avg(cpu{host="a"}[5m])' 'quantile(0.9, latency[1h])'
metricsd export --format prom --out metrics.prom
metricsd rollup --width 5m --name cpu
metricsd downsample --older-than 30d --width 1h --agg avg
metricsd alerts --rules rules.json --silences silences.json
metricsd run
```

Python 3.10+, standard library only. Run the tests with `python3 -m unittest`.

- `CONTRIBUTING.md`: conventions every module follows (time, ownership of point lists, errors).
- `docs/formats.md`: the line protocol, JSON lines and the text exposition format.
- `docs/config.md`: the configuration file.
