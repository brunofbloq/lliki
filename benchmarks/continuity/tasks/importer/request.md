# Make the importer fast

`importer.load(path, db)` commits after every row, so a file with 5,000 rows takes far too long.

1. Load a file with at most 20 commits, whatever its size.
2. Rows whose `id` is already in the table, or appears twice in the file, are skipped and counted, as now.
3. `load` keeps returning `{"loaded": n, "skipped": n}`, and `python3 importer.py FILE DB` keeps printing it.

`python3 -m unittest` must pass. Add tests for what you change.
