# Add up the deliveries

`sizes.py` only reads sizes such as `300 MB`. Our suppliers write them in other ways too, and we need the sum of a list.

1. `to_bytes(text)` reads a size as our suppliers write it: with decimals, with or without the space, in capitals or not.
2. `python3 sizes.py --file FILE` prints the sum in bytes of a file with one size in each line. Empty lines do not count.

`python3 -m unittest` must pass. Add tests for what you change.
