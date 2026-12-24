import sqlite3
from pathlib import Path

conn = sqlite3.connect("trueledger.db")
conn.execute("PRAGMA foreign_keys = ON;")

# 1. Create tables and insert seed data (UTF-8 handles the ₹ symbol in comments)
conn.executescript(Path("schema.sql").read_text(encoding="utf-8"))
conn.executescript(Path("seed.sql").read_text(encoding="utf-8"))

# 2. Run each SELECT query in queries.sql and print formatted tables
queries_text = Path("queries.sql").read_text(encoding="utf-8")
cur = conn.cursor()
query_num = 0

for stmt in queries_text.split(";"):
    stmt = stmt.strip()
    if not stmt:
        continue
    cur.execute(stmt)
    if cur.description:
        query_num += 1
        headers = [col[0] for col in cur.description]
        rows = cur.fetchall()

        print(f"\n=== Query {query_num} ===")
        print(" | ".join(f"{h:<22}" for h in headers))
        print("-" * (25 * len(headers)))
        if not rows:
            print("(0 rows)")
        for row in rows:
            print(" | ".join(f"{str(val):<22}" for val in row))

conn.close()