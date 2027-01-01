# Prices for each zone

Parcels no longer cost the same in the whole country. I have sent you the table with the prices of the four zones in our conversation.

1. `price(zone, grams)` in `parcels.py` returns the price in cents from this table. A zone that is not in the table, a weight of 0 or less, or a weight above the last one of the zone raises `ValueError`.
2. `python3 parcels.py ZONE GRAMS` prints the price.

`python3 -m unittest` must pass. Add tests for what you change.
