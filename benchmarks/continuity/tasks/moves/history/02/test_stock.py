import unittest

import stock


class MoveTests(unittest.TestCase):
    def test_move(self):
        goods = {"shelf": 5}
        stock.move(goods, "cart", "shelf", 2)
        self.assertEqual(goods, {"shelf": 3, "cart": 2})

    def test_not_enough(self):
        with self.assertRaises(ValueError):
            stock.move({"shelf": 1}, "cart", "shelf", 2)


if __name__ == "__main__":
    unittest.main()
