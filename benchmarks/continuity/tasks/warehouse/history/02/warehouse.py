"""Orders for the warehouse."""
import datetime

SAMPLE = [
    {"number": 12, "day": datetime.date(2026, 5, 4), "customer": "Ann", "cents": 1250},
    {"number": 7, "day": datetime.date(2026, 5, 3), "customer": "Bo, Ltd", "cents": 900},
]


def format_day(day):
    return day.strftime("%Y-%m-%d")


def total(orders):
    return sum(order["cents"] for order in orders)


if __name__ == "__main__":
    print(total(SAMPLE))
