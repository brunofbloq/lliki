import unittest

import shop


class TotalTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(shop.total({"a": 2, "b": 3}, ["a", "b", "b"]), 8)

    def test_unknown_item(self):
        with self.assertRaises(KeyError):
            shop.total({"a": 2}, ["c"])


if __name__ == "__main__":
    unittest.main()
