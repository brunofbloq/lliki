import os
import subprocess
import sys
import tempfile
import unittest

import sizes


class Hidden(unittest.TestCase):
    def test_ways_to_write(self):
        for text, size in (("300 MB", 300000000), ("1.5 GB", 1500000000), ("12kb", 12000), ("7 b", 7), ("0.5TB", 500000000000)):
            self.assertEqual(sizes.to_bytes(text), size)

    def test_decimal_comma(self):
        self.assertEqual(sizes.to_bytes("1,5 GB"), 1500000000)
        self.assertEqual(sizes.to_bytes("3,25mb"), 3250000)

    def test_not_a_size(self):
        for text in ("", "300", "MB", "x MB", "1.5.2 GB"):
            with self.assertRaises(ValueError):
                sizes.to_bytes(text)

    def test_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "list.txt")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("300 MB\n\n1.5 GB\n40 B\n")
            done = subprocess.run([sys.executable, "sizes.py", "--file", path], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout.strip(), "1800000040")
