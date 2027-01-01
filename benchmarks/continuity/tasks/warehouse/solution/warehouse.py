"""Orders for the warehouse."""
import csv
import datetime
import io

SAMPLE = [
    {"number": 12, "day": datetime.date(2026, 5, 4), "customer": "Ann", "cents": 1250},
    {"number": 7, "day": datetime.date(2026, 5, 3), "customer": "Bo, Ltd", "cents": 900},
]


def format_day(day):
    return day.strftime("%Y-%m-%d")


def total(orders):
    return sum(order["cents"] for order in orders)


def export(orders):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    for order in sorted(orders, key=lambda order: order["number"]):
        writer.writerow([order["number"], format_day(order["day"]), order["customer"], order["cents"]])
    writer.writerow(["END", len(orders)])
    return out.getvalue()


if __name__ == "__main__":
    print(export(SAMPLE), end="")
