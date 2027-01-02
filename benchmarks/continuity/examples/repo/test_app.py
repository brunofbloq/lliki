import unittest

import app


class AddTests(unittest.TestCase):
    def test_small(self):
        self.assertEqual(app.add(1, 2), 3)

    def test_zero(self):
        self.assertEqual(app.add(0, 0), 0)
