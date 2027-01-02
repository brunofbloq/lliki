import os
import sqlite3
import tempfile
import unittest

import importer


def write(text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
    handle.write(text)
    handle.close()
    return handle.name


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")

    def load(self, text):
        path = write(text)
        self.addCleanup(os.unlink, path)
        return importer.load(path, self.db)

    def test_counts(self):
        result = self.load("id,payer,amount\na,Ann,5\nb,Bo,7\na,Ann,5\n")
        self.assertEqual(result, {"loaded": 2, "skipped": 1})


if __name__ == "__main__":
    unittest.main()
