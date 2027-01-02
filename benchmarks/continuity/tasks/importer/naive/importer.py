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
    before = conn.total_changes
    with open(path, newline="", encoding="utf-8") as handle:
        rows = [(r["id"], r["payer"], float(r["amount"]) if r["amount"] else None) for r in csv.DictReader(handle)]
    conn.executemany("INSERT OR IGNORE INTO payments VALUES (?, ?, ?)", rows)
    conn.commit()
    loaded = conn.total_changes - before
    return {"loaded": loaded, "skipped": len(rows) - loaded}


if __name__ == "__main__":
    print(load(sys.argv[1], sys.argv[2]))
