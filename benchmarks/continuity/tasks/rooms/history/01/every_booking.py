"""Compares rooms.book with a simple count of every minute."""
import unittest

import rooms

GRID = range(rooms.OPEN, rooms.CLOSE + 1, 15)
OLD = [(600, 660), (720, 840)]


class EveryBooking(unittest.TestCase):
    def test_book(self):
        used = {minute for start, end in OLD for minute in range(start, end)}
        wrong = 0
        for start in GRID:
            for end in GRID:
                if start < end:
                    try:
                        rooms.book(OLD, start, end)
                        free = True
                    except ValueError:
                        free = False
                    wrong += free != used.isdisjoint(range(start, end))
        self.assertEqual(wrong, 0, "bookings with a wrong answer")
