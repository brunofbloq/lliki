"""Payments of a bank file: python3 ledger.py FILE"""
import sys

import months


def read(path):
    """The rows of a file as ``(day, cents)``. A line is ``2026-05-03;1250;rent``."""
    with open(path, encoding="utf-8") as lines:
        rows = [line.split(";") for line in lines if line.strip()]
    return [(day, int(cents)) for day, cents, _ in rows]


def total(rows):
    return sum(cents for _, cents in rows)


def main(argv):
    if len(argv) != 1:
        print("usage: ledger.py FILE", file=sys.stderr)
        return 2
    rows = read(argv[0])
    for month, cents in months.by_month(rows):
        print(month, cents)
    print("total", total(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
