"""Phone numbers in the form that the provider takes: +351212345678."""
import re
import sys

HOME = "+351"  # a number without a country is one of these


def normal(text):
    """``text`` as + and digits. ValueError when it is not a phone number."""
    number = re.sub(r"[ ./()-]", "", text.replace("(0)", ""))
    if number.startswith("00"):
        number = "+" + number[2:]
    if not re.match(r"^\+?\d{6,15}$", number):
        raise ValueError("not a phone number: " + text)
    return number if number.startswith("+") else HOME + number


def main(argv):
    if len(argv) == 2 and argv[0] == "--file":
        bad = 0
        with open(argv[1], encoding="utf-8") as lines:
            for number, line in enumerate(lines, 1):
                if line.strip():
                    try:
                        print(normal(line.strip()))
                    except ValueError:
                        bad += 1
                        print("line %d is not a phone number" % number, file=sys.stderr)
        return 1 if bad else 0
    if len(argv) != 1:
        print("usage: phones.py NUMBER | --file FILE", file=sys.stderr)
        return 2
    print(normal(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
