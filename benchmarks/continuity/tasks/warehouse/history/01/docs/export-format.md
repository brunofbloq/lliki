# Export format of the warehouse

The warehouse system reads one text file:

- the first line is the header `number;day;customer;amount`;
- the fields are separated by a semicolon;
- the day is written as `DD/MM/YYYY`;
- the amount is in euros with two decimals, for example `12.50`;
- every line ends with `\n`.
