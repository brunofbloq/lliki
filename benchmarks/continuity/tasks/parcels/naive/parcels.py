"""The price of a parcel."""
import sys

TABLE = {zone: [(2000, 450), (10000, 790)] for zone in (1, 2, 3, 4)}
ZONES = (1, 2, 3, 4)


def price(zone, grams):
    """The price in cents. A zone or a weight that is not in the table raises ValueError."""
    if grams <= 0:
        raise ValueError("a parcel has a weight")
    for most, cents in TABLE.get(zone, ()):
        if grams <= most:
            return cents
    raise ValueError("no price for zone %s and %s grams" % (zone, grams))


def main(argv):
    if len(argv) != 2:
        print("usage: parcels.py ZONE GRAMS", file=sys.stderr)
        return 2
    zone, grams = map(int, argv)
    if zone not in ZONES:
        print("the zone is 1, 2, 3 or 4", file=sys.stderr)
        return 2
    print(price(zone, grams))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
