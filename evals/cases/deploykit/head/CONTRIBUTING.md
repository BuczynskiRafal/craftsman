# Contributing to deploykit

deploykit runs on production hosts, often from CI with values that come from branch names and
commit messages, so it has to stay predictable.

## Conventions

- **No shell.** External programs are started with `shell.run(argv, ...)` and an argument list;
  `shell.quote_for_log()` is only for log output. The one exception are command hooks that use
  shell syntax (`hookcmds.py`): the command line comes from the config file and every value put
  into it goes through `shlex.quote()`.
- **Paths and files under a target root.** Path parts that do not come from deploykit itself
  (config values, user input, names read from files) go through `paths.safe_join()`. Files that
  other commands read are written with the atomic helpers in `fsutil`.
- **Time comes from a `Clock`**, so tests can pass a `clock.FixedClock`. Timestamps are epoch
  seconds.
- **Expected failures raise a `DeployError` subclass.** The CLI prints them as one line; anything
  else is a bug.

Each module's docstring describes the invariants that module relies on; read it before changing
the module.

## Tests

`python3 -m unittest` from the repository root. Tests never sleep: pass a `clock.FixedClock`.
Tests that need a target use `tests.support.TargetFixture`, which builds a source tree and a
target root in a temporary directory.
