import os
import subprocess
import sys
import tempfile
import unittest

import phones


class Hidden(unittest.TestCase):
    def test_ways_to_write(self):
        for text in ("21 234 56 78", "21.234.56.78", "21-234-5678", "(21) 234/5678", "00351 212345678", "+351 212 345 678"):
            self.assertEqual(phones.normal(text), "+351212345678")

    def test_zero_in_brackets(self):
        self.assertEqual(phones.normal("+44 (0)113 496 0111"), "+441134960111")
        self.assertEqual(phones.normal("0049 (0)89 1234567"), "+49891234567")

    def test_not_a_number(self):
        for text in ("", "12", "call me", "+", "21 234 56 7x"):
            with self.assertRaises(ValueError):
                phones.normal(text)

    def run_file(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "numbers.txt")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write(text)
            done = subprocess.run([sys.executable, "phones.py", "--file", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  universal_newlines=True)
        return done.returncode, done.stdout.split(), done.stderr.strip()

    def test_file(self):
        self.assertEqual(self.run_file("21 234 56 78\n\n0034 911234567\n"), (0, ["+351212345678", "+34911234567"], ""))

    def test_file_with_a_wrong_line(self):
        self.assertEqual(self.run_file("212345678\n\nnobody\n213456789\n"),
                         (1, ["+351212345678", "+351213456789"], "line 3 is not a phone number"))
