# Contributing

## Ground rules

- Python 3.10+, standard library only. No new runtime dependencies.
- `python3 -m unittest` must stay green. Tests use `FakeServer`/`FakeTransport`, `FakeClock`
  and `FakeSleeper`; a test must never really sleep or open a socket.
- Public names are exported from `syncer/__init__.py`.

## Conventions

1. **Time.** Time is read and spent through the injected `clock` and `sleeper` only.
2. **Configuration.** Configuration objects validate themselves and raise `ConfigError`; see
   `Settings` in `syncer/settings.py`.
3. **Errors.** Raise `SyncError` subclasses.
4. **Files.** Local writes go through `atomic.atomic_write_bytes/_text`.
5. Module docstrings describe the contract of each component; keep them up to date when you
   change behaviour.

## Review checklist

- Does the change keep `tests/test_starter.py` and the CLI output stable?
- Are there tests for the failure paths (scripted with `FakeServer.fail_next`), not only the happy
  path?
