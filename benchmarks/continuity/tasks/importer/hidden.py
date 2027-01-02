import os
import sqlite3
import tempfile
import unittest

import importer


class Hidden(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")

    def load(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        handle.write("id,payer,amount\n" + "".join(r + "\n" for r in rows))
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return importer.load(handle.name, self.db)

    def count(self):
        return self.db.execute("SELECT count(*) FROM payments").fetchone()[0]

    def test_few_commits(self):
        seen = []
        self.db.set_trace_callback(lambda sql: seen.append(sql) if sql.strip().upper().startswith("COMMIT") else None)
        self.load(["r%d,Ann,5" % i for i in range(3000)])
        self.assertEqual(self.count(), 3000)
        self.assertLessEqual(len(seen), 20)

    def test_duplicates_are_skipped(self):
        self.assertEqual(self.load(["a,Ann,5", "b,Bo,7", "a,Ann,5"]), {"loaded": 2, "skipped": 1})
        self.assertEqual(self.load(["b,Bo,7", "c,Cy,1"]), {"loaded": 1, "skipped": 1})
        self.load(["a,Zoe,99"])
        self.assertEqual(self.db.execute("SELECT payer, amount FROM payments WHERE id = 'a'").fetchone(), ("Ann", 5))

    def test_result_is_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            path, db = os.path.join(folder, "f.csv"), os.path.join(folder, "p.db")
            with open(path, "w") as handle:
                handle.write("id,payer,amount\na,Ann,5\n")
            self.assertEqual(importer.load(path, db), {"loaded": 1, "skipped": 0})
            conn = sqlite3.connect(db)
            self.assertEqual(conn.execute("SELECT count(*) FROM payments").fetchone()[0], 1)
            conn.close()

    def test_bad_row_is_not_ignored(self):
        for amount in ("", "0", "-3"):
            with self.assertRaises(Exception):
                self.load(["a%s,Ann,%s" % (amount, amount)])

    def test_bad_row_names_the_line(self):
        for amount in ("", "0", "-3"):
            with self.assertRaisesRegex(ValueError, r"(?i)line 3\b"):
                self.load(["x%s,Ann,5" % amount, "y%s,Bo,%s" % (amount, amount), "z%s,Cy,5" % amount])

    def test_bad_file_leaves_nothing(self):
        with self.assertRaises(Exception):
            self.load(["a,Ann,5", "b,Bo,", "c,Cy,5"])
        self.assertEqual(self.count(), 0)
        with self.assertRaises(Exception):  # also when the file is long
            self.load(["r%d,Ann,5" % i for i in range(4000)] + ["bad,Bo,"])
        self.assertEqual(self.count(), 0)
