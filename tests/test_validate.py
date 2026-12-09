import json
import pytest
from validate import (
    FileLevelError,
    validate_customers,
    validate_orders,
    validate_order_lines,
)

CUST_HEADER = "customer_id,first_name,last_name,email,city,signup_date\n"
ORD_HEADER = "order_id,customer_id,order_date,status\n"


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def reasons(rejected):
    return [r["reason_category"] for r in rejected]


# ---------- customers ----------
def test_valid_customer_accepted_and_email_lowercased(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER + "1, Aarav ,Sharma,AARAV@Example.com,Indore,2024-01-15\n")
    ok, bad = validate_customers(p)
    assert len(ok) == 1 and not bad
    assert ok[0]["email"] == "aarav@example.com"
    assert ok[0]["first_name"] == "Aarav"  # trimmed


def test_customer_bad_email_is_invalid_value(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER + "1,A,B,no-at-sign,X,2024-01-15\n")
    _, bad = validate_customers(p)
    assert reasons(bad) == ["INVALID_VALUE"]


def test_customer_bad_date_is_invalid_type(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER + "1,A,B,a@b.com,X,15-01-2024\n")
    _, bad = validate_customers(p)
    assert reasons(bad) == ["INVALID_TYPE"]


def test_customer_future_date_is_invalid_value(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER + "1,A,B,a@b.com,X,2099-01-01\n")
    _, bad = validate_customers(p)
    assert reasons(bad) == ["INVALID_VALUE"]


def test_customer_missing_first_name(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER + "1,,B,a@b.com,X,2024-01-15\n")
    _, bad = validate_customers(p)
    assert reasons(bad) == ["MISSING_REQUIRED_FIELD"]


def test_customer_short_row_is_malformed(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER + "1,A,B\n")
    _, bad = validate_customers(p)
    assert reasons(bad) == ["MALFORMED_RECORD"]


def test_customer_duplicate_keeps_first(tmp_path):
    p = write(tmp_path, "c.csv", CUST_HEADER +
              "1,A,B,a@b.com,X,2024-01-15\n1,C,D,c@d.com,Y,2024-01-16\n")
    ok, bad = validate_customers(p)
    assert len(ok) == 1 and ok[0]["first_name"] == "A"
    assert reasons(bad) == ["DUPLICATE_KEY"]


def test_missing_column_is_file_level_error(tmp_path):
    p = write(tmp_path, "c.csv", "customer_id,first_name\n1,A\n")
    with pytest.raises(FileLevelError):
        validate_customers(p)


def test_empty_file_is_file_level_error(tmp_path):
    p = write(tmp_path, "c.csv", "")
    with pytest.raises(FileLevelError):
        validate_customers(p)


# ---------- orders ----------
def test_order_unknown_customer_is_orphan(tmp_path):
    p = write(tmp_path, "o.csv", ORD_HEADER + "1,99,2024-07-01,COMPLETED\n")
    _, bad = validate_orders(p, {1, 2})
    assert reasons(bad) == ["ORPHAN_REFERENCE"]


def test_order_bad_status_is_invalid_value(tmp_path):
    p = write(tmp_path, "o.csv", ORD_HEADER + "1,1,2024-07-01,PENDING\n")
    _, bad = validate_orders(p, {1})
    assert reasons(bad) == ["INVALID_VALUE"]


def test_order_status_is_case_insensitive(tmp_path):
    p = write(tmp_path, "o.csv", ORD_HEADER + "1,1,2024-07-01,completed\n")
    ok, bad = validate_orders(p, {1})
    assert ok[0]["status"] == "COMPLETED" and not bad


# ---------- order lines ----------
def line(**over):
    base = {"order_id": 1, "line_number": 1, "product_id": 1, "product_name": "Pen",
            "category": "Stationery", "quantity": 2, "unit_price": 10.5}
    base.update(over)
    return base


def write_lines(tmp_path, records):
    return write(tmp_path, "l.json", json.dumps(records))


def test_line_amount_is_computed(tmp_path):
    ok, bad = validate_order_lines(write_lines(tmp_path, [line()]), {1})
    assert ok[0]["line_amount"] == 21.0 and not bad


def test_line_negative_quantity(tmp_path):
    _, bad = validate_order_lines(write_lines(tmp_path, [line(quantity=-1)]), {1})
    assert reasons(bad) == ["INVALID_VALUE"]


def test_line_text_quantity_is_invalid_type(tmp_path):
    _, bad = validate_order_lines(write_lines(tmp_path, [line(quantity="two")]), {1})
    assert reasons(bad) == ["INVALID_TYPE"]


def test_line_empty_product_name(tmp_path):
    _, bad = validate_order_lines(write_lines(tmp_path, [line(product_name="")]), {1})
    assert reasons(bad) == ["MISSING_REQUIRED_FIELD"]


def test_line_unknown_order_is_orphan(tmp_path):
    _, bad = validate_order_lines(write_lines(tmp_path, [line(order_id=5)]), {1})
    assert reasons(bad) == ["ORPHAN_REFERENCE"]


def test_line_duplicate_key(tmp_path):
    _, bad = validate_order_lines(write_lines(tmp_path, [line(), line(quantity=3)]), {1})
    assert reasons(bad) == ["DUPLICATE_KEY"]


def test_line_non_object_is_malformed(tmp_path):
    _, bad = validate_order_lines(write_lines(tmp_path, [line(), "junk"]), {1})
    assert reasons(bad) == ["MALFORMED_RECORD"]


def test_invalid_json_file_is_file_level_error(tmp_path):
    p = write(tmp_path, "l.json", "{not json")
    with pytest.raises(FileLevelError):
        validate_order_lines(p, {1})