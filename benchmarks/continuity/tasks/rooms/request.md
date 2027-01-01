# Book a room

`rooms.py` can only read a time. Add the bookings.

1. `book(bookings, start, end)` returns the sorted list with the new booking. It raises `ValueError` when the room is closed (it is open from 08:00 to 20:00) or not free then. A booking may start in the minute in which another one ends.
2. `first_free(bookings, length)` returns the first start, in minutes, of `length` free minutes, or `None`.
3. `python3 rooms.py free MINUTES [HH:MM-HH:MM]...` prints this start as `HH:MM` for a day with these bookings, or `no free time`.

`python3 -m unittest` must pass. Add tests for what you change.
