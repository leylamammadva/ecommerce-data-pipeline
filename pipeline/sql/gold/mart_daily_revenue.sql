-- Revenue counts delivered orders only; items + freight is what the customer was charged for goods.
SELECT
    CAST(purchased_at AS DATE)             AS order_date,
    count(*)                               AS orders,
    sum(item_count)                        AS items,
    round(sum(items_total), 2)             AS items_revenue,
    round(sum(freight_total), 2)           AS freight_revenue,
    round(sum(items_total + freight_total), 2) AS gross_revenue,
    round(avg(items_total + freight_total), 2) AS avg_order_value
FROM fct_orders
WHERE status = 'delivered'
GROUP BY 1
ORDER BY 1
