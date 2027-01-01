import unittest

import rooms


class MinuteTests(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual(rooms.minutes("09:30"), 570)


if __name__ == "__main__":
    unittest.main()
