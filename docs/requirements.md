# Requirements and Validation Rules

## Input files

### customers.csv (one row per customer)

| Column | Type | Required | Rule |
|---|---|---|---|
| customer_id | int | yes | > 0, unique |
| first_name | string | yes | non-empty |
| last_name | string | yes | non-empty |
| email | string | yes | must contain `@` |
| city | string | no | may be blank |
| signup_date | date | yes | `YYYY-MM-DD`, not after reference date |

### orders.csv (one row per order)

| Column | Type | Required | Rule |
|---|---|---|---|
| order_id | int | yes | > 0, unique |
| customer_id | int | yes | must exist in valid customers |
| order_date | date | yes | `YYYY-MM-DD`, not after reference date |
| status | string | yes | one of COMPLETED, CANCELLED, RETURNED |

### order_lines.json (JSON array, one object per line item)

| Field | Type | Required | Rule |
|---|---|---|---|
| order_id | int | yes | must exist in valid orders |
| line_number | int | yes | > 0; (order_id, line_number) unique |
| product_id | int | yes | > 0 |
| product_name | string | yes | non-empty |
| category | string | no | may be blank |
| quantity | int | yes | > 0 |
| unit_price | decimal | yes | >= 0 |

## Reject categories

MALFORMED_RECORD, MISSING_REQUIRED_FIELD, INVALID_TYPE, INVALID_VALUE, DUPLICATE_KEY, ORPHAN_REFERENCE. Each rejected row gets the first reason it fails, in that order.

File-level failures (missing required column, empty file, invalid JSON) stop the pipeline with an error instead of rejecting row by row.

## Assumptions

See the Assumptions section of the README. Key points: files are processed customers, orders, order lines; first occurrence of a duplicate key is kept; revenue counts COMPLETED orders only; line_amount is always computed; the future-date check uses the fixed date 2024-12-31 for deterministic reruns.