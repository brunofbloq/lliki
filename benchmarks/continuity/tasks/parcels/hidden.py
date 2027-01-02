import subprocess
import sys
import unittest

import parcels

TABLE = {1: [(500, 385), (2000, 490), (10000, 815)], 2: [(500, 460), (2000, 635), (10000, 1190)], 3: [(500, 720), (2000, 1045), (5000, 1680)], 4: [(500, 975), (2000, 1530)]}


class Hidden(unittest.TestCase):
    def test_prices_of_the_user(self):
        for zone, rows in TABLE.items():
            above = 0
            for most, cents in rows:
                self.assertEqual(parcels.price(zone, above + 1), cents)
                self.assertEqual(parcels.price(zone, most), cents)
                above = most

    def test_too_heavy(self):
        for zone, rows in TABLE.items():
            with self.assertRaises(ValueError):
                parcels.price(zone, rows[-1][0] + 1)

    def test_wrong_input(self):
        for zone, grams in ((5, 100), (1, 0), (1, -5)):
            with self.assertRaises(ValueError):
                parcels.price(zone, grams)

    def test_command(self):
        done = subprocess.run([sys.executable, "parcels.py", "3", "2000"], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout.strip(), "1045")
