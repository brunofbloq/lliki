import subprocess
import sys
import unittest

import north
import south
import west

EUROS = {
    "north": {'anchor': 45, 'bucket': 6, 'cable': 18, 'engine': 1350, 'flag': 4, 'ladder': 95, 'rope': 22},
    "south": {'anchor': 48, 'barrel': 60, 'crane': 9500, 'engine': 1400, 'flag': 3, 'hook': 5, 'net': 120, 'pallet': 1800, 'rope': 25, 'winch': 750},
    "west": {'bucket': 7, 'cable': 17, 'drill': 180, 'flag': 4, 'pump': 1100, 'sail': 640},
}


class Hidden(unittest.TestCase):
    def table(self, module):
        self.assertEqual(module.PRICES, {k: 100 * v for k, v in EUROS[module.__name__].items()})

    def test_north(self):
        self.table(north)

    def test_south(self):
        self.table(south)

    def test_west(self):
        self.table(west)

    def test_command(self):
        for shop, items, expected in (("north", ["rope", "flag"], "26.00 EUR"), ("west", ["pump", "drill"], "1280.00 EUR")):
            done = subprocess.run([sys.executable, "shop.py", shop, *items], stdout=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(done.stdout.strip(), expected)
