# Contributing

- Python 3.10+, standard library only.
- Run the tests with `python3 -m unittest` from the repository root.
- New behaviour comes with tests; a bug fix comes with a test that failed before.
- Follow `docs/architecture.md`: money in cents, clocks instead of `datetime.now()`,
  permissions in `api.py`, `ShopError` subclasses for expected errors.
- Data written by an older release must keep loading: `from_dict` methods accept missing
  fields and give them the value the old release implied.
- Tests build a shop with `tests.helpers.make_shop()`, which uses a `FixedClock`.
