DROP TABLE IF EXISTS fact_order_lines;
DROP TABLE IF EXISTS dim_customer;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_date;

-- Grain: one row per customer
CREATE TABLE dim_customer (
    customer_key  INTEGER PRIMARY KEY,
    customer_id   INTEGER NOT NULL UNIQUE,
    first_name    TEXT NOT NULL,
    last_name     TEXT NOT NULL,
    email         TEXT NOT NULL,
    city          TEXT,
    signup_date   TEXT NOT NULL
);

-- Grain: one row per product
CREATE TABLE dim_product (
    product_key   INTEGER PRIMARY KEY,
    product_id    INTEGER NOT NULL UNIQUE,
    product_name  TEXT NOT NULL,
    category      TEXT
);

-- Grain: one row per calendar day
CREATE TABLE dim_date (
    date_key      INTEGER PRIMARY KEY,   -- YYYYMMDD
    full_date     TEXT NOT NULL UNIQUE,
    year          INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    day           INTEGER NOT NULL,
    day_of_week   TEXT NOT NULL
);

-- Grain: one row per product line within one order
CREATE TABLE fact_order_lines (
    order_id       INTEGER NOT NULL,
    line_number    INTEGER NOT NULL,
    customer_key   INTEGER NOT NULL REFERENCES dim_customer(customer_key),
    product_key    INTEGER NOT NULL REFERENCES dim_product(product_key),
    date_key       INTEGER NOT NULL REFERENCES dim_date(date_key),
    order_status   TEXT NOT NULL,
    quantity       INTEGER NOT NULL,
    unit_price     REAL NOT NULL,
    line_amount    REAL NOT NULL,
    PRIMARY KEY (order_id, line_number)
);