import csv
import json
from datetime import date, datetime

# Fixed reference date so reruns are deterministic (no date.today())
REFERENCE_DATE = date(2024, 12, 31)
VALID_STATUS = {"COMPLETED", "CANCELLED", "RETURNED"}


# creating custom exceptions for file-level and row-level errors
class FileLevelError(Exception):
    """Raised when a whole file is unusable (missing columns, empty, unreadable)."""


class RowError(Exception):
    def __init__(self, category, detail):
        self.category = category
        self.detail = detail


# ---------- helpers ----------
def clean(v):
    return v.strip() if isinstance(v, str) else v


def is_blank(v):
    return v is None or (isinstance(v, str) and v.strip() == "")


def require(rec, fields):
    for f in fields:
        if is_blank(rec.get(f)):
            raise RowError("MISSING_REQUIRED_FIELD", f"{f} is empty")


def to_int(rec, field):
    try:
        return int(str(rec[field]).strip())
    except (ValueError, TypeError):
        raise RowError("INVALID_TYPE", f"{field}='{rec[field]}' is not an integer")


def to_float(rec, field):
    try:
        return round(float(str(rec[field]).strip()), 2)
    except (ValueError, TypeError):
        raise RowError("INVALID_TYPE", f"{field}='{rec[field]}' is not a number")


def to_date(rec, field):
    try:
        d = datetime.strptime(str(rec[field]).strip(), "%Y-%m-%d").date()
    except ValueError:
        raise RowError("INVALID_TYPE", f"{field}='{rec[field]}' is not YYYY-MM-DD")
    if d > REFERENCE_DATE:
        raise RowError("INVALID_VALUE", f"{field}={d} is in the future")
    return d.isoformat()


def reject(file_name, row_no, err, raw):
    return {
        "source_file": file_name,
        "row_number": row_no,
        "reason_category": err.category,
        "reason_detail": err.detail,
        "raw_record": json.dumps(raw, default=str),
    }


def read_csv_rows(path, required_cols):
    """Yield (row_number, dict_or_None, raw). None means malformed row."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        try:
            header = [h.strip() for h in next(reader)]
        except StopIteration:
            raise FileLevelError(f"{path} is empty")
        missing = [c for c in required_cols if c not in header]
        if missing:
            raise FileLevelError(f"{path} is missing columns: {missing}")
        for i, row in enumerate(reader, start=2):  # row 1 = header
            if len(row) != len(header):
                yield i, None, row
            else:
                yield i, dict(zip(header, row)), row


# ---------- customers ----------
def validate_customers(path):
    cols = ["customer_id", "first_name", "last_name", "email", "city", "signup_date"]
    accepted, rejected, seen = [], [], set()
    for i, rec, raw in read_csv_rows(path, cols):
        try:
            if rec is None:
                raise RowError("MALFORMED_RECORD", f"expected {len(cols)} columns, got {len(raw)}")
            rec = {k: clean(v) for k, v in rec.items()}
            require(rec, ["customer_id", "first_name", "last_name", "email", "signup_date"])
            cid = to_int(rec, "customer_id")
            signup = to_date(rec, "signup_date")
            if cid <= 0:
                raise RowError("INVALID_VALUE", "customer_id must be > 0")
            if "@" not in rec["email"]:
                raise RowError("INVALID_VALUE", "email has no '@'")
            if cid in seen:
                raise RowError("DUPLICATE_KEY", f"customer_id {cid} already seen")
            seen.add(cid)
            accepted.append({
                "customer_id": cid,
                "first_name": rec["first_name"],
                "last_name": rec["last_name"],
                "email": rec["email"].lower(),
                "city": rec["city"],
                "signup_date": signup,
            })
        except RowError as e:
            rejected.append(reject("customers.csv", i, e, raw))
    return accepted, rejected


# ---------- orders ----------
def validate_orders(path, valid_customer_ids):
    cols = ["order_id", "customer_id", "order_date", "status"]
    accepted, rejected, seen = [], [], set()
    for i, rec, raw in read_csv_rows(path, cols):
        try:
            if rec is None:
                raise RowError("MALFORMED_RECORD", f"expected {len(cols)} columns, got {len(raw)}")
            rec = {k: clean(v) for k, v in rec.items()}
            require(rec, cols)
            oid = to_int(rec, "order_id")
            cid = to_int(rec, "customer_id")
            odate = to_date(rec, "order_date")
            status = rec["status"].upper()
            if oid <= 0:
                raise RowError("INVALID_VALUE", "order_id must be > 0")
            if status not in VALID_STATUS:
                raise RowError("INVALID_VALUE", f"status '{status}' not allowed")
            if oid in seen:
                raise RowError("DUPLICATE_KEY", f"order_id {oid} already seen")
            if cid not in valid_customer_ids:
                raise RowError("ORPHAN_REFERENCE", f"customer_id {cid} not in valid customers")
            seen.add(oid)
            accepted.append({"order_id": oid, "customer_id": cid,
                             "order_date": odate, "status": status})
        except RowError as e:
            rejected.append(reject("orders.csv", i, e, raw))
    return accepted, rejected


# ---------- order lines ----------
def validate_order_lines(path, valid_order_ids):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise FileLevelError(f"{path} is not valid JSON: {e}")
    if not isinstance(data, list) or len(data) == 0:
        raise FileLevelError(f"{path} must be a non-empty JSON array")

    required = ["order_id", "line_number", "product_id", "product_name", "quantity", "unit_price"]
    accepted, rejected, seen = [], [], set()
    for i, rec in enumerate(data, start=1):
        try:
            if not isinstance(rec, dict):
                raise RowError("MALFORMED_RECORD", "entry is not a JSON object")
            rec = {k: clean(v) for k, v in rec.items()}
            require(rec, required)
            oid = to_int(rec, "order_id")
            ln = to_int(rec, "line_number")
            pid = to_int(rec, "product_id")
            qty = to_int(rec, "quantity")
            price = to_float(rec, "unit_price")
            if ln <= 0 or pid <= 0:
                raise RowError("INVALID_VALUE", "line_number and product_id must be > 0")
            if qty <= 0:
                raise RowError("INVALID_VALUE", f"quantity {qty} must be > 0")
            if price < 0:
                raise RowError("INVALID_VALUE", f"unit_price {price} must be >= 0")
            if (oid, ln) in seen:
                raise RowError("DUPLICATE_KEY", f"line ({oid},{ln}) already seen")
            if oid not in valid_order_ids:
                raise RowError("ORPHAN_REFERENCE", f"order_id {oid} not in valid orders")
            seen.add((oid, ln))
            accepted.append({
                "order_id": oid, "line_number": ln, "product_id": pid,
                "product_name": rec["product_name"],
                "category": rec.get("category") or "",
                "quantity": qty, "unit_price": price,
                "line_amount": round(qty * price, 2),
            })
        except RowError as e:
            rejected.append(reject("order_lines.json", i, e, rec if isinstance(rec, dict) else rec))
    return accepted, rejected


if __name__ == "__main__":
    c_ok, c_bad = validate_customers("data/raw/customers.csv")
    o_ok, o_bad = validate_orders("data/raw/orders.csv", {c["customer_id"] for c in c_ok})
    l_ok, l_bad = validate_order_lines("data/raw/order_lines.json", {o["order_id"] for o in o_ok})
    print("customers", len(c_ok), "accepted,", len(c_bad), "rejected")
    print("orders   ", len(o_ok), "accepted,", len(o_bad), "rejected")
    print("lines    ", len(l_ok), "accepted,", len(l_bad), "rejected")
    for r in c_bad + o_bad + l_bad:
        print(r["source_file"], r["row_number"], r["reason_category"])