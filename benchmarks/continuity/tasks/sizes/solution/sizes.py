"""Sizes of deliveries in bytes: python3 sizes.py SIZE"""
import re
import sys

UNITS = {"B": 1, "KB": 10 ** 3, "MB": 10 ** 6, "GB": 10 ** 9, "TB": 10 ** 12}


def to_bytes(text):
    """The bytes of a size such as ``300 MB``. ValueError when it is not a size."""
    match = re.match(r"^(\d+(?:\.\d+)?) ?([KMGT]?B)$", text.replace(",", ".").upper())
    if not match:
        raise ValueError("not a size: " + text)
    return round(float(match.group(1)) * UNITS[match.group(2)])


def main(argv):
    if len(argv) == 2 and argv[0] == "--file":
        with open(argv[1], encoding="utf-8") as lines:
            print(sum(to_bytes(line.strip()) for line in lines if line.strip()))
        return 0
    if len(argv) != 1:
        print("usage: sizes.py SIZE | --file FILE", file=sys.stderr)
        return 2
    print(to_bytes(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
