import os
import subprocess
import sys
import tempfile
import unittest

import ledger
import months

ROWS = [("2026-05-30", 100), ("2026-06-01", 20), ("2026-05-31", -7), ("2025-06-02", 3)]


class Hidden(unittest.TestCase):
    def test_total(self):
        self.assertEqual(ledger.total(ROWS), 116)

    def test_sorted_rows(self):
        self.assertEqual(months.by_month([("2026-04-01", 5), ("2026-05-01", 6), ("2026-05-02", 1)]), [("2026-04", 5), ("2026-05", 7)])

    def test_rows_in_any_order(self):
        self.assertEqual(list(map(tuple, months.by_month(ROWS))), [("2025-06", 3), ("2026-05", 93), ("2026-06", 20)])

    def test_command(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "bank.txt")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("2026-04-03;1250;rent\n2026-05-04;-300;food\n")
            done = subprocess.run([sys.executable, "ledger.py", path], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout.splitlines(), ["2026-04 1250", "2026-05 -300", "total 950"])
