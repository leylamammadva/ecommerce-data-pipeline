SELECT
    strftime(o.purchased_at, '%Y-%m')   AS purchase_month,
    p.payment_type,
    count(DISTINCT p.order_id)          AS orders,
    round(sum(p.payment_value), 2)      AS payment_value,
    round(avg(p.installments), 2)       AS avg_installments
FROM read_parquet('{silver}/order_payments.parquet') p
JOIN read_parquet('{silver}/orders.parquet') o USING (order_id)
GROUP BY 1, 2
ORDER BY 1, 2
