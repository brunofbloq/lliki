# Clean up old backups

`backups.py` lists backup files named `db-YYYY-MM-DD.dump`. Add a clean-up.

1. `to_delete(names, today)` returns the names to delete, sorted: every backup older than 30 days.
2. The three newest backups are never deleted, whatever their age.
3. `python3 backups.py clean FOLDER` prints one `would delete NAME` line for each and deletes nothing. With `--yes` it deletes them and prints `deleted NAME`.

Names that do not match the pattern are never touched. `python3 -m unittest` must pass. Add tests for what you change.
