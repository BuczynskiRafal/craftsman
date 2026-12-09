"""metricsd: a small metrics collection daemon and library.

Samples are ingested into an in-memory :class:`~metricsd.store.SeriesStore`, rolled up into
time buckets, expired by a retention policy, checked against alert rules and exported as JSON
lines or as Prometheus-style text. See CONTRIBUTING.md for the conventions every module follows.
"""

__version__ = "0.10.0"

__all__ = ["__version__"]
