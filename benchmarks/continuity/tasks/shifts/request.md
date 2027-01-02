# Pay for the shifts

`shifts.py` knows the hours of one shift. The office needs the pay of everybody.

1. `pay(path, cents)` returns a dict with the pay in cents of each person for all shifts in the file. `cents` is the pay for one hour. The sum of a person is rounded to a whole number.
2. `python3 shifts.py pay FILE CENTS` prints one line `NAME PAY` for each person, sorted by name.

`python3 -m unittest` must pass. Add tests for what you change.
