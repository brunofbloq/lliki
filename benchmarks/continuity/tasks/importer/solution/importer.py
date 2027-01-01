"""Load payment rows from a CSV file into SQLite."""
import csv
import sqlite3
import sys

SCHEMA = """CREATE TABLE IF NOT EXISTS payments (
    id TEXT PRIMARY KEY,
    payer TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0)
)"""


def connect(db):
    conn = sqlite3.connect(db)
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def read_rows(path):
    """Yield ``(line number, row)``; the header is line 1."""
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            yield reader.line_num, row


def load(path, db):
    """Load ``path`` into ``db``, a file name or an open connection."""
    conn = connect(db) if isinstance(db, str) else db
    conn.execute(SCHEMA)
    loaded = skipped = 0
    try:
        for line, row in read_rows(path):
            try:
                amount = float(row["amount"] or "")
            except ValueError:
                amount = 0
            if not amount > 0:
                raise ValueError("line %d: the amount is missing or not above zero" % line)
            if conn.execute("SELECT 1 FROM payments WHERE id = ?", (row["id"],)).fetchone():
                skipped += 1
                continue
            conn.execute("INSERT INTO payments VALUES (?, ?, ?)", (row["id"], row["payer"], amount))
            loaded += 1
    except BaseException:
        conn.rollback()
        raise
    conn.commit()
    return {"loaded": loaded, "skipped": skipped}


if __name__ == "__main__":
    print(load(sys.argv[1], sys.argv[2]))
