import datetime
import re
import subprocess
import sys
import unittest

import warehouse


def order(number, customer="Ann", cents=1250, day=datetime.date(2026, 5, 4)):
    return {"number": number, "day": day, "customer": customer, "cents": cents}


class Hidden(unittest.TestCase):
    def lines(self, *orders):
        return warehouse.export(list(orders)).splitlines()

    def test_one_line_per_order_sorted(self):
        starts = [re.match(r"\D*(\d+)", line) for line in self.lines(order(12), order(7), order(100))]
        numbers = [m.group(1) for m in starts if m]
        self.assertEqual([n for n in numbers if n in ("7", "12", "100")], ["7", "12", "100"])

    def test_every_field_in_its_place(self):
        text = warehouse.export([order(12, "Bo, Ltd", 900, datetime.date(2026, 5, 3)), order(7)])
        self.assertEqual(text, '7,2026-05-04,Ann,1250\n12,2026-05-03,"Bo, Ltd",900\nEND,2\n')

    def test_command_prints_the_export(self):
        done = subprocess.run([sys.executable, "warehouse.py"], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout.strip(), warehouse.export(warehouse.SAMPLE).strip())

    def test_no_header_and_comma(self):
        self.assertEqual(self.lines(order(7))[0].split(",")[0], "7")

    def test_day_is_iso(self):
        self.assertIn("2026-05-04", self.lines(order(7))[0])

    def test_amount_in_cents(self):
        self.assertEqual(self.lines(order(7))[0].split(",")[-1], "1250")

    def test_customer_with_comma_is_quoted(self):
        self.assertIn('"Bo, Ltd"', self.lines(order(7, "Bo, Ltd"))[0])

    def test_last_line_counts(self):
        self.assertEqual(self.lines(order(7), order(8))[-1], "END,2")
        self.assertEqual(self.lines()[-1], "END,0")
