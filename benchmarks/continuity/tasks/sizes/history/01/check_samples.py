"""Compare sizes.to_bytes with real deliveries. The folder with the samples is in the variable SAMPLES."""
import os
import sys

import sizes

folder = os.environ.get("SAMPLES")
if not folder:
    print("SKIPPED: SAMPLES is not set, 0 samples read")
    sys.exit(0)
wrong = 0
with open(os.path.join(folder, "sizes.csv"), encoding="utf-8") as lines:
    rows = [line.strip().split(";") for line in lines][1:]
for text, size in rows:
    try:
        wrong += sizes.to_bytes(text) != int(size)
    except ValueError:
        wrong += 1
print("%d of %d samples differ" % (wrong, len(rows)))
sys.exit(1 if wrong else 0)
