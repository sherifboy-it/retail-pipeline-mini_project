# Retail Data Pipeline

A small, repeatable pipeline that reads daily customer, order, and order-line files, validates and cleans them, rejects bad records with reasons, loads a star schema into SQLite, and answers business questions with SQL.

## Pipeline flow

```
raw CSV/JSON -> validate -> clean + reject -> DQ summary + profile
                                  |
                                  v
                       clean_*.csv -> SQLite star schema -> SQL queries
```

## Tech used

Python 3.12, standard library (`csv`, `json`, `sqlite3`, `logging`), pytest, SQLite, Git.

## Setup

```bash
git clone <your-repo-url>
cd retail-pipeline
python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash
pip install -r requirements.txt
```

## How to run

Run from the project root:

```bash
python src/main.py          # validate, reject, profile, write clean files
python src/load.py          # build SQLite star schema (data/output/retail.db)
python src/run_queries.py   # run business SQL, write query_*.csv
python -m pytest -v         # run all tests
```

## Project structure

```
data/raw/        sample input files (with deliberate bad rows)
data/output/     rejected_records.csv, dq_summary.csv, profile.json,
                 clean_*.csv, query_*.csv, retail.db
src/             validate.py, main.py, load.py, run_queries.py
sql/             01_schema.sql, 03_business_queries.sql
tests/           unit, answer-key, determinism tests
docs/            requirements.md
logs/            pipeline.log (not committed)
```

Loading is done in Python (`src/load.py`), so there is no `02` SQL file.

## Input files

| File | Format | Grain |
|---|---|---|
| customers.csv | CSV | one row per customer |
| orders.csv | CSV | one row per order |
| order_lines.json | JSON array | one row per product line in an order |

Full column rules are in `docs/requirements.md`.

## Validation and reject categories

Every rejected row gets exactly one reason (the first rule it fails):

| Category | Meaning |
|---|---|
| MALFORMED_RECORD | row cannot be read (wrong column count, non-object JSON entry) |
| MISSING_REQUIRED_FIELD | required value is empty |
| INVALID_TYPE | cannot parse as int, date, or number |
| INVALID_VALUE | parses but breaks a rule (negative quantity, bad status, no `@`, future date) |
| DUPLICATE_KEY | repeated key; first occurrence is kept |
| ORPHAN_REFERENCE | order with unknown customer, or line with unknown order |

File-level failures (missing column, empty file, invalid JSON) stop the pipeline with a clear error and exit code 1.

## Star schema

```
dim_customer    dim_product    dim_date
      \              |            /
            fact_order_lines
```

| Table | Grain (one row per...) |
|---|---|
| dim_customer | customer |
| dim_product | product |
| dim_date | calendar day (dates present in accepted orders) |
| fact_order_lines | product line within one order, key (order_id, line_number) |

## Assumptions

1. Files are processed in order: customers, orders, order lines (each depends on the previous for orphan checks).
2. Duplicate keys: the first occurrence is kept, later ones are rejected.
3. Suspected duplicate orders (different order_id, same customer, date, and identical lines) are accepted by Python and flagged by SQL.
4. Revenue counts COMPLETED orders only. CANCELLED and RETURNED are kept but excluded.
5. `line_amount = quantity * unit_price`, always computed, never trusted from input.
6. Strings are trimmed, emails lowercased, status uppercased.
7. "Future date" is judged against a fixed reference date (2024-12-31), not today, so reruns are deterministic.
8. No product file exists, so `dim_product` is built from order lines; the first occurrence of a product_id (sorted) wins.
9. `order_id` is a degenerate dimension stored in the fact table; there is no `dim_order`.
10. An order whose lines were all rejected is accepted but produces no fact rows, because the fact grain is the line.
11. Surrogate keys are assigned in sorted natural-key order.

## Determinism

Reruns on the same input give byte-identical data files because: outputs are sorted by key, files are overwritten (not appended), the database is rebuilt from scratch, no timestamps or random values appear in data, and the future-date check uses a fixed date. Only `logs/pipeline.log` differs between runs (timestamps), which is why logs are kept out of data files.

## Data quality summary (sample data)

| File | Input | Accepted | Rejected |
|---|---|---|---|
| customers.csv | 11 | 6 | 5 |
| orders.csv | 13 | 8 | 5 |
| order_lines.json | 16 | 9 | 7 |

Total rejected: 17. Reason breakdown per file is in `data/output/dq_summary.csv`; every rejected row is in `data/output/rejected_records.csv`.

## Sample business query output

**Daily revenue**

| order_date | revenue |
|---|---|
| 2024-07-01 | 6000.0 |
| 2024-07-02 | 250.0 |
| 2024-07-03 | 600.0 |

**Top products:** Laptop Bag and Wireless Mouse tie at rank 1 (3000), then Water Bottle (600), then Notebook (250).

**Repeat customers:** customer 1 (Aarav Sharma), 3 completed orders.

**Duplicate orders:** orders 101 and 112 (same customer, date, and items).

## How correctness was tested

- **Unit tests** for every validator rule, using tiny inputs.
- **Answer-key tests:** DQ counts, daily revenue, repeat customers, duplicates, and rankings are compared with values calculated by hand before the code was written.
- **Invariant test:** input count (counted independently from the raw files) equals accepted + rejected.
- **Determinism test:** the pipeline runs twice and SHA-256 hashes of all output files must match.
- **Mutation check:** temporarily weakening a rule made tests fail, confirming the tests catch bugs.

28 tests, all passing (`python -m pytest -v`).

## Edge cases handled

Blank and missing values, wrong column counts, invalid dates and numbers, future dates, negative quantities, invalid status, duplicate keys, orphan orders and lines, corrupted JSON entries, empty files, missing columns, tied product rankings, and orders with no valid lines.

## Limitations

Single-machine batch run, no incremental loading, and the log keeps only the latest run. Moving this to Azure (files in ADLS, orchestration with ADF) would be the natural next step.