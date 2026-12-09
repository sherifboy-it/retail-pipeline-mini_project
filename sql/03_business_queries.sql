-- name: daily_revenue
-- Revenue per day, COMPLETED orders only
SELECT d.full_date AS order_date,
       ROUND(SUM(f.line_amount), 2) AS revenue
FROM fact_order_lines f
JOIN dim_date d ON d.date_key = f.date_key
WHERE f.order_status = 'COMPLETED'
GROUP BY d.full_date
ORDER BY d.full_date;

-- name: top_products
-- Products ranked by revenue (COMPLETED only); ties broken by name
SELECT RANK() OVER (ORDER BY SUM(f.line_amount) DESC) AS revenue_rank,
       p.product_name,
       SUM(f.quantity) AS units_sold,
       ROUND(SUM(f.line_amount), 2) AS revenue
FROM fact_order_lines f
JOIN dim_product p ON p.product_key = f.product_key
WHERE f.order_status = 'COMPLETED'
GROUP BY p.product_key, p.product_name
ORDER BY revenue DESC, p.product_name;

-- name: repeat_customers
-- Customers with more than one COMPLETED order
SELECT c.customer_id,
       c.first_name || ' ' || c.last_name AS customer_name,
       COUNT(DISTINCT f.order_id) AS completed_orders
FROM fact_order_lines f
JOIN dim_customer c ON c.customer_key = f.customer_key
WHERE f.order_status = 'COMPLETED'
GROUP BY c.customer_key
HAVING COUNT(DISTINCT f.order_id) > 1
ORDER BY completed_orders DESC, c.customer_id;

-- name: duplicate_orders
-- Suspected duplicates: different order_id, same customer, same date, identical line items
WITH order_sig AS (
    SELECT order_id, customer_key, date_key,
           GROUP_CONCAT(product_key || ':' || quantity || ':' || unit_price, '|') AS signature
    FROM (SELECT * FROM fact_order_lines ORDER BY order_id, line_number)
    GROUP BY order_id, customer_key, date_key
)
SELECT a.order_id, a.customer_key, a.date_key, a.signature,
       COUNT(*) OVER (PARTITION BY a.customer_key, a.date_key, a.signature) AS orders_in_group
FROM order_sig a
WHERE (a.customer_key, a.date_key, a.signature) IN (
    SELECT customer_key, date_key, signature
    FROM order_sig
    GROUP BY customer_key, date_key, signature
    HAVING COUNT(*) > 1
)
ORDER BY a.customer_key, a.date_key, a.order_id;