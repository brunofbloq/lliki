import os
import tempfile
import unittest

import shifts


class HourTests(unittest.TestCase):
    def test_hours(self):
        self.assertEqual(shifts.hours("08:00", "16:30"), 8.5)

    def test_read(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "week.txt")
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("Ann 08:00 16:30\n\nBo 09:00 12:00\n")
            self.assertEqual(shifts.read(path), [("Ann", "08:00", "16:30"), ("Bo", "09:00", "12:00")])


if __name__ == "__main__":
    unittest.main()
