import os
import subprocess
import sys
import tempfile
import unittest

import labels


class Hidden(unittest.TestCase):
    def test_form(self):
        self.assertEqual(labels.label("Bo", "Mill Lane 1", "York"), "Bo\nMill Lane 1\nYORK\n--\n")

    def test_long_lines_are_cut(self):
        self.assertEqual(labels.label("N" * 28, "S" * 29, "t" * 40), "N" * 28 + "\n" + "S" * 28 + "\n" + "T" * 28 + "\n--\n")

    def test_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "list.txt")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("Cy;Hill 2;Bath\n\nAnn;Road 3;Leeds\n")
            done = subprocess.run([sys.executable, "labels.py", path], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout, "Cy\nHill 2\nBATH\n--\nAnn\nRoad 3\nLEEDS\n--\n")
