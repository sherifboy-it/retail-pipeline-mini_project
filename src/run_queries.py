import csv
import re
import sqlite3
from pathlib import Path

OUT = Path("data/output")
SQL_FILE = Path("sql/03_business_queries.sql")


def main():
    text = SQL_FILE.read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    queries = list(zip(parts[1::2], parts[2::2]))

    conn = sqlite3.connect(OUT / "retail.db")
    for name, sql in queries:
        cur = conn.execute(sql)
        cols = [c[0] for c in cur.description]
        rows = cur.fetchall()
        with open(OUT / f"query_{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        print(f"\n== {name} ({len(rows)} rows) ==")
        print(cols)
        for r in rows:
            print(r)
    conn.close()


if __name__ == "__main__":
    main()