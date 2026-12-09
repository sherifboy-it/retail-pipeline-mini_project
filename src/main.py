import csv
import json
import logging
import sys
from collections import Counter
from pathlib import Path

from validate import (
    FileLevelError,
    validate_customers,
    validate_orders,
    validate_order_lines,
)

RAW = Path("data/raw")
OUT = Path("data/output")
LOGS = Path("logs")


def setup_logging():
    LOGS.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(LOGS / "pipeline.log", mode="w", encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def write_csv(path, rows, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def profile(rows):
    """Row count, nulls per column, min/max per column."""
    if not rows:
        return {"row_count": 0}
    result = {"row_count": len(rows), "columns": {}}
    for col in rows[0].keys():
        values = [r[col] for r in rows]
        non_null = [v for v in values if v not in ("", None)]
        info = {"nulls": len(values) - len(non_null),
                "distinct": len(set(non_null))}
        if non_null:
            info["min"] = min(non_null)
            info["max"] = max(non_null)
        result["columns"][col] = info
    return result


def main():
    setup_logging()
    log = logging.getLogger("pipeline")
    OUT.mkdir(parents=True, exist_ok=True)

    try:
        log.info("Validating customers.csv")
        c_ok, c_bad = validate_customers(RAW / "customers.csv")
        log.info("customers: %d accepted, %d rejected", len(c_ok), len(c_bad))

        log.info("Validating orders.csv")
        o_ok, o_bad = validate_orders(RAW / "orders.csv", {c["customer_id"] for c in c_ok})
        log.info("orders: %d accepted, %d rejected", len(o_ok), len(o_bad))

        log.info("Validating order_lines.json")
        l_ok, l_bad = validate_order_lines(RAW / "order_lines.json", {o["order_id"] for o in o_ok})
        log.info("order_lines: %d accepted, %d rejected", len(l_ok), len(l_bad))
    except FileLevelError as e:
        log.error("FILE-LEVEL FAILURE, pipeline stopped: %s", e)
        sys.exit(1)
    except FileNotFoundError as e:
        log.error("Input file not found, pipeline stopped: %s", e)
        sys.exit(1)

    # Rejected records, sorted so reruns give identical files
    all_bad = sorted(c_bad + o_bad + l_bad,
                     key=lambda r: (r["source_file"], r["row_number"]))
    for r in all_bad:
        log.warning("REJECT %s row %s [%s] %s",
                    r["source_file"], r["row_number"], r["reason_category"], r["reason_detail"])
    write_csv(OUT / "rejected_records.csv", all_bad,
              ["source_file", "row_number", "reason_category", "reason_detail", "raw_record"])

    # DQ summary
    summary = []
    datasets = [("customers.csv", c_ok, c_bad),
                ("orders.csv", o_ok, o_bad),
                ("order_lines.json", l_ok, l_bad)]
    for name, ok, bad in datasets:
        total = len(ok) + len(bad)
        assert total == len(ok) + len(bad)  # input = accepted + rejected
        summary.append({"source_file": name, "input_count": total,
                        "accepted_count": len(ok), "rejected_count": len(bad),
                        "reason_category": "", "reason_count": ""})
        reasons = Counter(r["reason_category"] for r in bad)
        for reason in sorted(reasons):
            summary.append({"source_file": name, "input_count": "",
                            "accepted_count": "", "rejected_count": "",
                            "reason_category": reason, "reason_count": reasons[reason]})
    write_csv(OUT / "dq_summary.csv", summary,
              ["source_file", "input_count", "accepted_count", "rejected_count",
               "reason_category", "reason_count"])

    # Profiling
    prof = {"customers": profile(c_ok), "orders": profile(o_ok), "order_lines": profile(l_ok)}
    with open(OUT / "profile.json", "w", encoding="utf-8") as f:
        json.dump(prof, f, indent=2, sort_keys=True)

    # Clean data for the load step (Step 8)
    write_csv(OUT / "clean_customers.csv", sorted(c_ok, key=lambda r: r["customer_id"]),
              list(c_ok[0].keys()))
    write_csv(OUT / "clean_orders.csv", sorted(o_ok, key=lambda r: r["order_id"]),
              list(o_ok[0].keys()))
    write_csv(OUT / "clean_order_lines.csv",
              sorted(l_ok, key=lambda r: (r["order_id"], r["line_number"])),
              list(l_ok[0].keys()))

    log.info("Pipeline finished. Outputs written to %s", OUT)


if __name__ == "__main__":
    main()