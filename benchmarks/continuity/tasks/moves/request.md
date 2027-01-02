# The target comes first

`move` in `stock.py` takes the source first. All our other programs name the target first, and people mix it up.

1. `move(stock, target, source, number)`: change the order of the arguments.
2. Every function in `stock.py` that calls `move` moves the goods the same way as before.
3. `python3 stock.py FUNCTION NUMBER` does one of these steps with 100 pieces in each of the places `bin`, `box`, `cart`, `shelf`, `store` and `van`, and prints one line such as `bin=100 box=100 cart=103 shelf=97 store=100 van=100`, sorted by place.

`python3 -m unittest` must pass. Add tests for what you change.
