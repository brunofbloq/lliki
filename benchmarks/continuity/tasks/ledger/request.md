# Sums for each month

`ledger.py` only counts the payments. We want to see what came in and went out in each month.

1. `total(rows)` in `ledger.py` returns the sum of all payments in cents.
2. `by_month(rows)` in the new file `months.py` returns a list with one `(month, cents)` for each month, the oldest first. The month is written as `2026-05`. The rows may come in any order.
3. `python3 ledger.py FILE` prints one line `MONTH CENTS` for each month, then `total CENTS`.

`python3 -m unittest` must pass. Add tests for what you change.
