import unittest

import warehouse


class WarehouseTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(warehouse.total(warehouse.SAMPLE), 2150)


if __name__ == "__main__":
    unittest.main()
