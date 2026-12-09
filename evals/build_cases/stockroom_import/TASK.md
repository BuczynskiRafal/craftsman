# Bulk import items from a CSV file

Stocktakes and supplier onboarding currently mean typing hundreds of `stockroom add` / `stockroom count`
commands. Warehouse staff keep the stock list in a spreadsheet and want to load it (saved as CSV) instead.
Add a `stockroom import FILE.csv` command and the library function behind it:

    from stockroom.importer import import_csv, ImportResult, RowError
    result = import_csv(store, path)   # store: stockroom.storage.Store, path: str

The CSV has a header row. Columns use the same names as `stockroom export`, in any order: `sku` (required),
`name` (required when the SKU is new), `quantity` (on-hand count), `location`, `reorder_level`, `unit_cost`
(e.g. `12.50`). Unknown extra columns are ignored.

- A row whose SKU already exists updates that item; otherwise it adds a new item. Every accepted row for an
  existing SKU counts as updated, even if no value changes. Rows are applied in file order: a later row for a
  SKU that an earlier row of the same file added updates that item.
- A blank or missing cell leaves the existing value unchanged; for a new item it takes the same default as `stockroom add`.
- A row that cannot be applied (e.g. no SKU, a non-numeric or negative quantity, an unknown location, a new SKU
  without a name) is skipped and reported; the other rows are still imported.
- `ImportResult` has `added: int`, `updated: int` and `errors: list[RowError]`; `RowError` has `line: int`
  (line number in the file, the header is line 1) and `message: str`.
- A file without a `sku` column is rejected with `stockroom.errors.ValidationError` and nothing is imported.
- CLI: `python -m stockroom [--store PATH] import FILE.csv` prints `added=N updated=M errors=K` on stdout and one
  `line L: message` per rejected row on stderr; exit status 0, or 1 when some rows were rejected
  (the CLI's documented convention).

Follow the project's existing conventions.
