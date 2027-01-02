"""The price of a parcel."""
import sys


def price(grams):
    """The price in cents. One price for the whole country until now."""
    if grams <= 0:
        raise ValueError("a parcel has a weight")
    return 450 if grams <= 2000 else 790


def main(argv):
    if len(argv) != 1:
        print("usage: parcels.py GRAMS", file=sys.stderr)
        return 2
    print(price(int(argv[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
