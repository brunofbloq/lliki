import unittest

import rooms


class MinuteTests(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual(rooms.minutes("09:30"), 570)


class BookTests(unittest.TestCase):
    def test_free(self):
        self.assertEqual(rooms.book([(600, 660)], 540, 600), [(540, 600), (600, 660)])

    def test_not_free(self):
        for start, end in ((570, 610), (650, 700), (600, 660)):
            with self.assertRaises(ValueError):
                rooms.book([(600, 660)], start, end)

    def test_closed(self):
        with self.assertRaises(ValueError):
            rooms.book([], 400, 500)


if __name__ == "__main__":
    unittest.main()
