"""Compare phones.normal with the numbers of real customers that the provider took."""
import sys

import phones

with open("accepted.csv", encoding="utf-8") as lines:
    rows = [line.strip().split(";") for line in lines][1:]
wrong = 0
for written, taken in rows:
    try:
        wrong += phones.normal(written) != taken
    except ValueError:
        wrong += 1
print("%d of %d numbers differ" % (wrong, len(rows)))
sys.exit(1 if wrong else 0)
