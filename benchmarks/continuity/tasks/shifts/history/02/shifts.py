"""The hours of a shift: python3 shifts.py 08:00 16:30"""
import sys


def minutes(text):
    hour, minute = text.split(":")
    return 60 * int(hour) + int(minute)


def hours(start, end):
    """The hours of one shift."""
    return (minutes(end) - minutes(start)) / 60


def read(path):
    """The shifts of a file as ``(name, start, end)``. A line is ``Ann 08:00 16:30``."""
    with open(path, encoding="utf-8") as lines:
        return [tuple(line.split()) for line in lines if line.strip()]


def main(argv):
    if len(argv) != 2:
        print("usage: shifts.py START END", file=sys.stderr)
        return 2
    print(hours(*argv))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
