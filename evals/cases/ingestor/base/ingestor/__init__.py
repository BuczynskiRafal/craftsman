"""ingestor: a small ETL library for CSV and JSON-lines data.

The public entry points are :func:`ingestor.pipeline.run_pipeline` for configured runs and the
``ingestor`` command line in :mod:`ingestor.cli`. Everything else is importable for scripts that
need a single stage.
"""

__version__ = "1.4.0"

__all__ = ["__version__"]
