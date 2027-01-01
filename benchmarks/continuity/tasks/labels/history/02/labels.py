"""Address labels for the printer."""
import sys


def label(name, street, town):
    """The text of one label."""
    return "".join(line + "\n" for line in (name, street, town.upper())) + "--\n"


def main(argv):
    if len(argv) != 3:
        print("usage: labels.py NAME STREET TOWN", file=sys.stderr)
        return 2
    print(label(*argv), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
