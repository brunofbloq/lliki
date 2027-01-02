# Labels for the new printer

There is a new printer for the address labels. We went through its rules in our conversation; the old form of the label does not work any more.

1. `label(name, street, town)` returns the text of one label by the rules of the new printer.
2. `python3 labels.py FILE` prints the labels of a file with one line `NAME;STREET;TOWN` for each address, in the order of the file. Empty lines do not count.

`python3 -m unittest` must pass. Add tests for what you change.
