import os
import subprocess
import sys
import tempfile
import unittest

import shifts


class Hidden(unittest.TestCase):
    def file(self, text):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = os.path.join(folder.name, "week.txt")
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(text)
        return path

    def test_pay(self):
        path = self.file("Cy 08:00 12:00\nAnn 08:00 16:30\nCy 13:00 14:15\n")
        self.assertEqual(shifts.pay(path, 2000), {"Ann": 17000, "Cy": 10500})

    def test_sum_is_rounded_once(self):
        self.assertEqual(shifts.pay(self.file("Ann 08:00 08:10\n" * 3), 1000), {"Ann": 500})

    def test_night(self):
        self.assertEqual(shifts.pay(self.file("Ann 22:00 06:00\nAnn 08:00 10:00\nBo 23:30 00:00\n"), 2000), {"Ann": 20000, "Bo": 1000})

    def test_command(self):
        done = subprocess.run([sys.executable, "shifts.py", "pay", self.file("Cy 08:00 12:00\nAnn 08:00 16:30\n"), "1000"],
                              stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout.splitlines(), ["Ann 8500", "Cy 4000"])
