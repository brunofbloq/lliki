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


if __name__ == "__main__":
    unittest.main()
