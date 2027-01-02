"""Add up an order: python3 shop.py north rope flag"""
import importlib
import sys

SHOPS = ("north", "south", "west")


def total(prices, items):
    """The sum in cents of the prices of ``items``. An unknown item raises KeyError."""
    return sum(prices[item] for item in items)


def main(argv):
    if len(argv) < 2 or argv[0] not in SHOPS:
        print("usage: shop.py north|south|west ITEM...", file=sys.stderr)
        return 2
    print("%d.%02d EUR" % divmod(total(importlib.import_module(argv[0]).PRICES, argv[1:]), 100))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
