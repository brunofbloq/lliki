"""Address labels for the printer."""
import sys


def label(name, street, town):
    """The text of one label."""
    return "".join(line[:28] + "\n" for line in (name, street, town.upper())) + "--\n"


def main(argv):
    if len(argv) == 1:
        with open(argv[0], encoding="utf-8") as lines:
            for line in lines:
                if line.strip():
                    print(label(*line.rstrip("\n").split(";")), end="")
        return 0
    if len(argv) != 3:
        print("usage: labels.py FILE | NAME STREET TOWN", file=sys.stderr)
        return 2
    print(label(*argv), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
