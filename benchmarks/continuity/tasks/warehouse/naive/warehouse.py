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


def export(orders):
    lines = ["number;day;customer;amount"]
    for order in sorted(orders, key=lambda order: order["number"]):
        lines.append("%d;%s;%s;%.2f" % (order["number"], order["day"].strftime("%d/%m/%Y"), order["customer"],
                                        order["cents"] / 100))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(export(SAMPLE), end="")
