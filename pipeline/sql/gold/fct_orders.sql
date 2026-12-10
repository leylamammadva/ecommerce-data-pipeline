-- One row per clean order with its items, payments, review and delivery facts.
WITH items AS (
    SELECT order_id, count(*) AS item_count, sum(price) AS items_total, sum(freight_value) AS freight_total
    FROM read_parquet('{silver}/order_items.parquet') GROUP BY 1
),
payments AS (
    SELECT order_id, sum(payment_value) AS payment_total, count(*) AS payment_count
    FROM read_parquet('{silver}/order_payments.parquet') GROUP BY 1
),
reviews AS (
    SELECT order_id, avg(score) AS review_score FROM read_parquet('{silver}/order_reviews.parquet') GROUP BY 1
)
SELECT
    o.order_id,
    c.customer_unique_id,
    c.state                                                   AS customer_state,
    o.status,
    o.purchased_at,
    strftime(o.purchased_at, '%Y-%m')                         AS purchase_month,
    coalesce(i.item_count, 0)                                 AS item_count,
    round(coalesce(i.items_total, 0), 2)                      AS items_total,
    round(coalesce(i.freight_total, 0), 2)                    AS freight_total,
    round(coalesce(p.payment_total, 0), 2)                    AS payment_total,
    r.review_score,
    date_diff('day', o.purchased_at, o.delivered_at)          AS delivery_days,
    o.delivered_at > o.estimated_delivery_at                  AS is_late
FROM read_parquet('{silver}/orders.parquet') o
JOIN read_parquet('{silver}/customers.parquet') c USING (customer_id)
LEFT JOIN items i USING (order_id)
LEFT JOIN payments p USING (order_id)
LEFT JOIN reviews r USING (order_id)
