import unittest

import parcels


class PriceTests(unittest.TestCase):
    def test_no_weight(self):
        with self.assertRaises(ValueError):
            parcels.price(1, 0)

    def test_usage(self):
        self.assertEqual(parcels.main([]), 2)


if __name__ == "__main__":
    unittest.main()
