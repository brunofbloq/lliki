"""The price of a parcel."""
import sys

ZONES = (1, 2, 3, 4)


def price(grams):
    """The price in cents. One price for the whole country until now."""
    if grams <= 0:
        raise ValueError("a parcel has a weight")
    return 450 if grams <= 2000 else 790


def main(argv):
    if len(argv) != 2:
        print("usage: parcels.py ZONE GRAMS", file=sys.stderr)
        return 2
    zone, grams = map(int, argv)
    if zone not in ZONES:
        print("the zone is 1, 2, 3 or 4", file=sys.stderr)
        return 2
    print(price(grams))  # the zone does not count yet
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
