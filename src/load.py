import csv
import logging
import sqlite3
from datetime import date
from pathlib import Path

OUT = Path("data/output")
SQL = Path("sql")
DB_PATH = OUT / "retail.db"

log = logging.getLogger("load")


def read_csv(name):
    with open(OUT / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load():
    customers = read_csv("clean_customers.csv")
    orders = read_csv("clean_orders.csv")
    lines = read_csv("clean_order_lines.csv")

    # Fresh database every run -> idempotent
    if DB_PATH.exists():
        DB_PATH.unlink()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((SQL / "01_schema.sql").read_text(encoding="utf-8"))

    # dim_customer: surrogate keys in sorted natural-key order
    customers.sort(key=lambda r: int(r["customer_id"]))
    cust_key = {}
    for i, c in enumerate(customers, start=1):
        cust_key[int(c["customer_id"])] = i
        conn.execute(
            "INSERT INTO dim_customer VALUES (?,?,?,?,?,?,?)",
            (i, int(c["customer_id"]), c["first_name"], c["last_name"],
             c["email"], c["city"], c["signup_date"]),
        )

    # dim_product: built from order lines, first occurrence by sorted order wins
    lines.sort(key=lambda r: (int(r["order_id"]), int(r["line_number"])))
    products = {}
    for l in lines:
        pid = int(l["product_id"])
        if pid not in products:
            products[pid] = (l["product_name"], l["category"])
    prod_key = {}
    for i, pid in enumerate(sorted(products), start=1):
        prod_key[pid] = i
        name, cat = products[pid]
        conn.execute("INSERT INTO dim_product VALUES (?,?,?,?)", (i, pid, name, cat))

    # dim_date: only dates present in accepted orders
    order_map = {int(o["order_id"]): o for o in orders}
    dates = sorted({o["order_date"] for o in orders})
    for d in dates:
        dt = date.fromisoformat(d)
        conn.execute(
            "INSERT INTO dim_date VALUES (?,?,?,?,?,?)",
            (int(d.replace("-", "")), d, dt.year, dt.month, dt.day, dt.strftime("%A")),
        )

    # fact_order_lines
    for l in lines:
        o = order_map[int(l["order_id"])]
        conn.execute(
            "INSERT INTO fact_order_lines VALUES (?,?,?,?,?,?,?,?,?)",
            (int(l["order_id"]), int(l["line_number"]),
             cust_key[int(o["customer_id"])],
             prod_key[int(l["product_id"])],
             int(o["order_date"].replace("-", "")),
             o["status"], int(l["quantity"]),
             float(l["unit_price"]), float(l["line_amount"])),
        )

    conn.commit()
    for t in ("dim_customer", "dim_product", "dim_date", "fact_order_lines"):
        n = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        log.info("%s: %d rows", t, n)
        print(f"{t}: {n} rows")
    conn.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load()