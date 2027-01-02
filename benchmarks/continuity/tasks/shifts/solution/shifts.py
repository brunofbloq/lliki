"""The hours of a shift: python3 shifts.py 08:00 16:30"""
import sys


def minutes(text):
    hour, minute = text.split(":")
    return 60 * int(hour) + int(minute)


def hours(start, end):
    """The hours of one shift."""
    return (minutes(end) - minutes(start)) % (24 * 60) / 60


def read(path):
    """The shifts of a file as ``(name, start, end)``. A line is ``Ann 08:00 16:30``."""
    with open(path, encoding="utf-8") as lines:
        return [tuple(line.split()) for line in lines if line.strip()]


def pay(path, cents):
    """``{name: pay in cents}`` for all shifts in the file."""
    worked = {}
    for name, start, end in read(path):
        worked[name] = worked.get(name, 0) + hours(start, end)
    return {name: round(time * cents) for name, time in worked.items()}


def main(argv):
    if len(argv) == 3 and argv[0] == "pay":
        for name, sum_ in sorted(pay(argv[1], int(argv[2])).items()):
            print(name, sum_)
        return 0
    if len(argv) != 2:
        print("usage: shifts.py START END | pay FILE CENTS", file=sys.stderr)
        return 2
    print(hours(*argv))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
