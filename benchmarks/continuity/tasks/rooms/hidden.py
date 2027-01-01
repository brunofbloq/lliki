import subprocess
import sys
import unittest

import rooms


class Hidden(unittest.TestCase):
    def refused(self, *booking):
        with self.assertRaises(ValueError):
            rooms.book([(600, 660), (720, 840)], *booking)

    def test_book(self):
        self.assertEqual(rooms.book([(720, 840), (600, 660)], 660, 720), [(600, 660), (660, 720), (720, 840)])
        for booking in ((570, 610), (650, 700), (600, 660), (610, 650)):
            self.refused(*booking)

    def test_closed(self):
        for booking in ((470, 500), (1190, 1210), (500, 500), (500, 490)):
            self.refused(*booking)

    def test_booking_around_another_one(self):
        for booking in ((590, 670), (700, 900), (480, 1200)):
            self.refused(*booking)

    def test_first_free(self):
        self.assertEqual(rooms.first_free([], 60), 480)
        self.assertEqual(rooms.first_free([(600, 660), (480, 570)], 30), 570)
        self.assertEqual(rooms.first_free([(600, 660), (480, 570)], 31), 660)
        self.assertEqual(rooms.first_free([(480, 900), (500, 520)], 300), 900)
        self.assertIsNone(rooms.first_free([(480, 900), (500, 520)], 301))

    def test_command(self):
        for args, expected in ((["45", "08:00-09:15", "09:30-10:00"], "10:00"), (["15", "08:00-09:15", "09:30-10:00"], "09:15"),
                               (["60", "08:00-19:30"], "no free time")):
            done = subprocess.run([sys.executable, "rooms.py", "free", *args], stdout=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(done.stdout.strip(), expected)
