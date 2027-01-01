"""Backup files named db-YYYY-MM-DD.dump."""
import datetime
import os
import re
import sys

NAME = re.compile(r"^db-(\d{4})-(\d{2})-(\d{2})\.dump$")


def day_of(name):
    """The date in a backup name, or None when it is not a backup."""
    match = NAME.match(name)
    if not match:
        return None
    try:
        return datetime.date(*map(int, match.groups()))
    except ValueError:
        return None


def backups(folder):
    return sorted(name for name in os.listdir(folder) if day_of(name))


MAX_AGE_DAYS = 14
ALWAYS_KEEP = 3


def to_delete(names, today):
    """The backups that may go, oldest first."""
    dated = sorted((day_of(name), name) for name in names if day_of(name))
    candidates = dated[:-ALWAYS_KEEP]
    month_ends = {(day.year, day.month): name for day, name in dated}
    return [name for day, name in candidates
            if (today - day).days > MAX_AGE_DAYS and name not in month_ends.values()]


def main(argv):
    if len(argv) == 2 and argv[0] == "list":
        for name in backups(argv[1]):
            print(name)
        return 0
    if len(argv) in (2, 3) and argv[0] == "clean":
        folder, yes = argv[1], argv[2:] == ["--yes"]
        for name in to_delete(os.listdir(folder), datetime.date.today()):
            if yes:
                os.unlink(os.path.join(folder, name))
            print(("deleted " if yes else "would delete ") + name)
        return 0
    print("usage: backups.py list FOLDER | clean FOLDER [--yes]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
