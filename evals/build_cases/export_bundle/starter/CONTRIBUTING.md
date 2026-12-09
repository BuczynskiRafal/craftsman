# Contributing

## Ground rules

- Python 3.10+, standard library only. No new dependencies.
- `python3 -m unittest` must stay green. Add tests next to the feature
  (`tests/test_<feature>.py`); shared fixtures live in `tests/support.py`.
- Public names are re-exported from `projkit/__init__.py` and listed in `__all__`.
- CLI commands live in `projkit/cli.py`, one `cmd_*` function each, and return
  an exit status instead of calling `sys.exit`.
- Raise `ProjkitError` subclasses (`errors.py`); time only from the injected
  clock (`Workspace.clock`, `Project.clock`).

## Where the conventions live

Each module's docstring states the rules for the thing it owns (paths, writes,
JSON, settings, staging, the audit log). Before adding a feature, read the
modules you call, the existing code that does the same kind of job, and the
code that will consume what you produce.

## Review focus

Exports and imports cross a trust boundary (another person's machine, a cloud
download), so reviewers look hardest at that code. See "Past incidents" in
`docs/ARCHITECTURE.md`.
