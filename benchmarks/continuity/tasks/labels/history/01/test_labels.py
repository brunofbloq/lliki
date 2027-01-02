import unittest

import labels


class LabelTests(unittest.TestCase):
    def test_label(self):
        self.assertEqual(labels.label("Ann Lee", "Long Road 3", "Leeds"), 'Ann Lee, Long Road 3, Leeds\n')


if __name__ == "__main__":
    unittest.main()
