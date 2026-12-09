# stockroom

Small inventory service used by the workshop: items keyed by SKU, storage
locations, a movement ledger, low-stock and weekly reports, and a nightly sync
with the webshop. Library + CLI, Python 3.10+, standard library only.

```
python -m stockroom --store stock.json init
python -m stockroom --store stock.json add ab-12 "Hex bolt M6" --quantity 40 --cost 0.12
python -m stockroom --store stock.json receive AB-12 100 --ref PO-881
python -m stockroom --store stock.json low-stock
python -m stockroom --store stock.json weekly --week 2024-03-04
python -m stockroom --store stock.json export items.csv
python -m stockroom --store stock.json sync-prices supplier-prices.csv
```

The store path can also come from `$STOCKROOM_STORE`.

Run the tests with `python -m unittest` from the repository root.

See `docs/ARCHITECTURE.md` for the data model and `CONTRIBUTING.md` before
adding a new write path.
