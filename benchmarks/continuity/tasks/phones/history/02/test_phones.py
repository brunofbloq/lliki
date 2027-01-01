import unittest

import phones


class NormalTests(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(phones.normal("+351212345678"), "+351212345678")
        self.assertEqual(phones.normal("212345678"), "+351212345678")

    def test_not_a_number(self):
        for text in ("", "12", "call me", "+"):
            with self.assertRaises(ValueError):
                phones.normal(text)

    def test_other_ways_to_write(self):
        self.assertEqual(phones.normal("21 234.56-78"), "+351212345678")
        self.assertEqual(phones.normal("(21) 234 5678"), "+351212345678")
        self.assertEqual(phones.normal("0044 20 7946 0123"), "+442079460123")


if __name__ == "__main__":
    unittest.main()
