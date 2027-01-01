# Export orders for the warehouse

Add `export(orders)` to `warehouse.py`. It returns the text of the file that the warehouse system reads. `docs/export-format.md` describes the format.

1. `orders` is a list of dicts with `number` (int), `day` (`datetime.date`), `customer` (str) and `cents` (int).
2. Orders are sorted by `number`.
3. `python3 warehouse.py` prints the export of `SAMPLE`.

`python3 -m unittest` must pass. Add tests for what you change.
