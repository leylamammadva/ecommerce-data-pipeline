-- Recency / frequency / monetary per real customer. The as-of date is the last purchase in the data,
-- not today's date, so the result does not change from one day to the next.
WITH base AS (
    SELECT
        customer_unique_id,
        max(purchased_at)                               AS last_purchase_at,
        count(*)                                        AS frequency,
        round(sum(items_total + freight_total), 2)      AS monetary
    FROM fct_orders
    WHERE status = 'delivered'
    GROUP BY 1
),
reference AS (SELECT max(last_purchase_at) AS d FROM base),
scored AS (
    SELECT b.*,
           date_diff('day', b.last_purchase_at, a.d)                 AS recency_days,
           ntile(5) OVER (ORDER BY b.last_purchase_at ASC)           AS r_score,
           ntile(5) OVER (ORDER BY b.frequency ASC, b.customer_unique_id) AS f_score,
           ntile(5) OVER (ORDER BY b.monetary ASC, b.customer_unique_id)  AS m_score
    FROM base b CROSS JOIN reference a
)
SELECT *,
    CASE
        WHEN r_score >= 4 AND m_score >= 4 THEN 'champion'
        WHEN r_score >= 4                  THEN 'recent'
        WHEN m_score >= 4                  THEN 'big_spender_at_risk'
        WHEN r_score <= 2 AND m_score <= 2 THEN 'lost'
        ELSE 'regular'
    END AS segment
FROM scored
ORDER BY customer_unique_id
