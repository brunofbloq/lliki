import datetime
import unittest

import warehouse


class WarehouseTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(warehouse.total(warehouse.SAMPLE), 2150)

    def test_format_day(self):
        self.assertEqual(warehouse.format_day(datetime.date(2026, 5, 4)), "2026-05-04")


if __name__ == "__main__":
    unittest.main()
