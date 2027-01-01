import subprocess
import sys
import unittest

import stock

WAYS = [('pick', 'shelf', 'cart'), ('pack', 'cart', 'box'), ('send', 'box', 'van'), ('take_back', 'van', 'shelf'), ('restock', 'store', 'shelf'), ('write_off', 'shelf', 'bin')]


class Hidden(unittest.TestCase):
    def test_move(self):
        goods = {"a": 5}
        stock.move(goods, "b", "a", 2)
        self.assertEqual(goods, {"a": 3, "b": 2})

    def test_every_step_goes_the_same_way(self):
        for name, source, target in WAYS:
            goods = {source: 9, target: 9}
            getattr(stock, name)(goods, 4)
            self.assertEqual((name, goods), (name, {source: 5, target: 13}))

    def test_command(self):
        done = subprocess.run([sys.executable, "stock.py", "pick", "3"], stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.stdout.strip(), "bin=100 box=100 cart=103 shelf=97 store=100 van=100")
