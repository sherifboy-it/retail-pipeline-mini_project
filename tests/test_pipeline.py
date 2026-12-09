import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "output"

DATA_FILES = [
    "rejected_records.csv", "dq_summary.csv", "profile.json",
    "clean_customers.csv", "clean_orders.csv", "clean_order_lines.csv",
    "query_daily_revenue.csv", "query_top_products.csv",
    "query_repeat_customers.csv", "query_duplicate_orders.csv",
]


def run_pipeline():
    for script in ("main.py", "load.py", "run_queries.py"):
        subprocess.run([sys.executable, f"src/{script}"], cwd=ROOT, check=True,
                       capture_output=True)


def read_csv(name):
    with open(OUT / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def hashes():
    return {n: hashlib.sha256((OUT / n).read_bytes()).hexdigest() for n in DATA_FILES}


# ---------- determinism ----------
def test_two_runs_give_identical_outputs():
    run_pipeline()
    first = hashes()
    run_pipeline()
    second = hashes()
    assert first == second


# ---------- invariant: input = accepted + rejected ----------
def raw_counts():
    with open(ROOT / "data/raw/customers.csv", newline="", encoding="utf-8") as f:
        c = sum(1 for _ in csv.reader(f)) - 1
    with open(ROOT / "data/raw/orders.csv", newline="", encoding="utf-8") as f:
        o = sum(1 for _ in csv.reader(f)) - 1
    l = len(json.loads((ROOT / "data/raw/order_lines.json").read_text(encoding="utf-8")))
    return {"customers.csv": c, "orders.csv": o, "order_lines.json": l}


def test_input_equals_accepted_plus_rejected():
    run_pipeline()
    expected = raw_counts()  # counted independently from the raw files
    for row in read_csv("dq_summary.csv"):
        if row["input_count"]:
            assert int(row["input_count"]) == expected[row["source_file"]]
            assert int(row["accepted_count"]) + int(row["rejected_count"]) == int(row["input_count"])


# ---------- answer key (hand-calculated in Step 3) ----------
def test_dq_counts_match_answer_key():
    run_pipeline()
    got = {r["source_file"]: (int(r["accepted_count"]), int(r["rejected_count"]))
           for r in read_csv("dq_summary.csv") if r["input_count"]}
    assert got == {"customers.csv": (6, 5), "orders.csv": (8, 5), "order_lines.json": (9, 7)}


def test_total_rejected_rows():
    run_pipeline()
    assert len(read_csv("rejected_records.csv")) == 17


def test_daily_revenue_matches_hand_calculation():
    run_pipeline()
    got = {r["order_date"]: float(r["revenue"]) for r in read_csv("query_daily_revenue.csv")}
    assert got == {"2024-07-01": 6000.0, "2024-07-02": 250.0, "2024-07-03": 600.0}


def test_repeat_customer_is_customer_1_only():
    run_pipeline()
    rows = read_csv("query_repeat_customers.csv")
    assert [(r["customer_id"], r["completed_orders"]) for r in rows] == [("1", "3")]


def test_duplicate_orders_flags_101_and_112():
    run_pipeline()
    ids = sorted(int(r["order_id"]) for r in read_csv("query_duplicate_orders.csv"))
    assert ids == [101, 112]


def test_top_products_tie_for_first():
    run_pipeline()
    rows = read_csv("query_top_products.csv")
    ranks = {r["product_name"]: int(r["revenue_rank"]) for r in rows}
    assert ranks["Laptop Bag"] == ranks["Wireless Mouse"] == 1
    assert ranks["Water Bottle"] == 3 and ranks["Notebook"] == 4