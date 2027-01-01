"""Bookings of a meeting room. A booking is (start, end) in minutes of one day; the end is not a part of it."""
import sys

OPEN, CLOSE = 8 * 60, 20 * 60


def minutes(text):
    """``"09:30"`` as minutes."""
    hour, minute = text.split(":")
    return 60 * int(hour) + int(minute)


def main(argv):
    if len(argv) == 1 and ":" in argv[0]:
        print(minutes(argv[0]))
        return 0
    print("usage: rooms.py HH:MM", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
