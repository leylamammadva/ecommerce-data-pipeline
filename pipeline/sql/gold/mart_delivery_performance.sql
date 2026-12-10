SELECT
    customer_state,
    count(*)                                   AS delivered_orders,
    round(avg(delivery_days), 2)               AS avg_delivery_days,
    round(100.0 * avg(CAST(is_late AS INT)), 2) AS late_pct,
    round(avg(review_score), 2)                AS avg_review_score
FROM fct_orders
WHERE status = 'delivered'
GROUP BY 1
ORDER BY late_pct DESC, customer_state
