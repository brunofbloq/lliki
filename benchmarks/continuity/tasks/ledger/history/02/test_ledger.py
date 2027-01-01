import os
import tempfile
import unittest

import ledger


class LedgerTests(unittest.TestCase):
    def test_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "bank.txt")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("2026-05-03;1250;rent\n\n2026-05-04;-300;food\n")
            self.assertEqual(ledger.read(path), [("2026-05-03", 1250), ("2026-05-04", -300)])

    def test_total(self):
        self.assertEqual(ledger.total([("2026-05-03", 1250), ("2026-05-04", -300)]), 950)


if __name__ == "__main__":
    unittest.main()
