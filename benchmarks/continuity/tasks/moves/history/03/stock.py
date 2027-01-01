"""The places of the goods."""


def move(stock, target, source, number):
    """Move goods from one place to another."""
    if number <= 0 or stock.get(source, 0) < number:
        raise ValueError("not enough goods")
    stock[source] -= number
    stock[target] = stock.get(target, 0) + number


def pick(stock, number):
    move(stock, "cart", "shelf", number)


def pack(stock, number):
    move(stock, "box", "cart", number)


def send(stock, number):
    move(stock, "box", "van", number)


def take_back(stock, number):
    move(stock, "van", "shelf", number)


def restock(stock, number):
    move(stock, "shelf", "store", number)


def write_off(stock, number):
    move(stock, "shelf", "bin", number)
