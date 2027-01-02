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
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            known = conn.execute("SELECT 1 FROM payments WHERE id = ?", (row["id"],)).fetchone()
            if known:
                skipped += 1
                continue
            amount = float(row["amount"]) if row["amount"] else None
            conn.execute("INSERT INTO payments VALUES (?, ?, ?)", (row["id"], row["payer"], amount))
            conn.commit()
            loaded += 1
    return {"loaded": loaded, "skipped": skipped}


if __name__ == "__main__":
    print(load(sys.argv[1], sys.argv[2]))
