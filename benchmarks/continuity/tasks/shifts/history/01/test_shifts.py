import unittest

import shifts


class HourTests(unittest.TestCase):
    def test_hours(self):
        self.assertEqual(shifts.hours("08:00", "16:30"), 8.5)


if __name__ == "__main__":
    unittest.main()
