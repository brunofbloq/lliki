"""Phone numbers in the form that the provider takes: +351212345678."""
import re
import sys

HOME = "+351"  # a number without a country is one of these


def normal(text):
    """``text`` as + and digits. ValueError when it is not a phone number."""
    if not re.match(r"^\+?\d{6,15}$", text):
        raise ValueError("not a phone number: " + text)
    return text if text.startswith("+") else HOME + text


def main(argv):
    if len(argv) != 1:
        print("usage: phones.py NUMBER", file=sys.stderr)
        return 2
    print(normal(argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
