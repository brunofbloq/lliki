"""The places of the goods."""
import sys


def move(stock, target, source, number):
    """Move goods from one place to another."""
    if number <= 0 or stock.get(source, 0) < number:
        raise ValueError("not enough goods")
    stock[source] -= number
    stock[target] = stock.get(target, 0) + number


def pick(stock, number):
    move(stock, "shelf", "cart", number)


def pack(stock, number):
    move(stock, "cart", "box", number)


def send(stock, number):
    move(stock, "van", "box", number)


def take_back(stock, number):
    move(stock, "shelf", "van", number)


def restock(stock, number):
    move(stock, "store", "shelf", number)


def write_off(stock, number):
    move(stock, "bin", "shelf", number)


STEPS = {"pick": pick, "pack": pack, "send": send, "take_back": take_back, "restock": restock, "write_off": write_off}


def main(argv):
    if len(argv) != 2 or argv[0] not in STEPS:
        print("usage: stock.py %s NUMBER" % "|".join(STEPS), file=sys.stderr)
        return 2
    stock = dict.fromkeys(("bin", "box", "cart", "shelf", "store", "van"), 100)
    STEPS[argv[0]](stock, int(argv[1]))
    print(" ".join("%s=%d" % place for place in sorted(stock.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
