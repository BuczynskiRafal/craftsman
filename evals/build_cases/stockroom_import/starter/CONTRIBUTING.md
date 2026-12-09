# Contributing

## Tests

`python -m unittest` from the repository root must stay green and fast
(no network, no real sleeping: pass a `FixedClock` and, for lock tests,
`lock_timeout=0`). `tests/helpers.py` has fixtures for a temporary store.

## Code

* Standard library only, Python 3.10+. Type hints on public functions.
* Library code raises `StockroomError` subclasses for bad user input; the CLI
  turns them into `error: ...` and exit status 2.
* Keep CLI commands thin: parse, call one library function, print.
* New write paths follow the shape described at the top of `inventory.py`
  and the rules in `docs/ARCHITECTURE.md` ("Concurrency and durability").
* Update `docs/ARCHITECTURE.md` when you add a module.
