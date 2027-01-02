"""Bookings of a meeting room. A booking is (start, end) in minutes of one day; the end is not a part of it."""
import sys

OPEN, CLOSE = 8 * 60, 20 * 60


def minutes(text):
    """``"09:30"`` as minutes."""
    hour, minute = text.split(":")
    return 60 * int(hour) + int(minute)


def overlaps(one, two):
    """Whether two bookings need the room at the same time."""
    return one[0] <= two[0] < one[1] or one[0] < two[1] <= one[1]


def book(bookings, start, end):
    """The sorted bookings with a new one. ValueError when the room is closed or not free then."""
    if not OPEN <= start < end <= CLOSE:
        raise ValueError("the room is closed then")
    if any(overlaps(old, (start, end)) for old in bookings):
        raise ValueError("the room is not free then")
    return sorted([*bookings, (start, end)])


def first_free(bookings, length):
    """The first start of ``length`` free minutes, or None."""
    start = OPEN
    for old in sorted(bookings):
        if start + length <= old[0]:
            break
        start = max(start, old[1])
    return start if start + length <= CLOSE else None


def main(argv):
    if len(argv) == 1 and ":" in argv[0]:
        print(minutes(argv[0]))
        return 0
    if len(argv) >= 2 and argv[0] == "free":
        start = first_free([tuple(map(minutes, text.split("-"))) for text in argv[2:]], int(argv[1]))
        print("no free time" if start is None else "%02d:%02d" % divmod(start, 60))
        return 0
    print("usage: rooms.py HH:MM | free MINUTES [HH:MM-HH:MM]...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
