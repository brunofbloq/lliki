# Phone numbers as customers write them

Customers write their phone numbers in many ways, and the provider refuses most of them.

1. `normal(text)` takes the ways of writing that our customers use: spaces, dots, hyphens, slashes, brackets, and `00` in place of `+`.
2. `python3 phones.py --file FILE` reads one number from each line, prints them in the normal form, and leaves out empty lines.
3. A line that is not a phone number is reported on the error output as `line N is not a phone number`; the others are still printed, and the exit code is 1.

`python3 -m unittest` must pass. Add tests for what you change.
