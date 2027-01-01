import unittest

import sizes


class SizeTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(sizes.to_bytes("300 MB"), 300000000)

    def test_not_a_size(self):
        for text in ("", "300", "MB", "x MB"):
            with self.assertRaises(ValueError):
                sizes.to_bytes(text)

    def test_other_ways_to_write(self):
        self.assertEqual(sizes.to_bytes("1.5 GB"), 1500000000)
        self.assertEqual(sizes.to_bytes("12kb"), 12000)


if __name__ == "__main__":
    unittest.main()
