CREATE OR REPLACE TEMP TABLE orders_candidates AS
WITH typed AS (
    SELECT
        trim(order_id)                                          AS order_id,
        trim(customer_id)                                       AS customer_id,
        lower(trim(order_status))                               AS status,
        try_cast(order_purchase_timestamp AS TIMESTAMP)         AS purchased_at,
        try_cast(order_approved_at AS TIMESTAMP)                AS approved_at,
        try_cast(order_delivered_carrier_date AS TIMESTAMP)     AS shipped_at,
        try_cast(order_delivered_customer_date AS TIMESTAMP)    AS delivered_at,
        try_cast(order_estimated_delivery_date AS TIMESTAMP)    AS estimated_delivery_at,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/orders.parquet')
),
ranked AS (
    SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY _ingested_at, purchased_at) AS _rn FROM typed
)
SELECT * EXCLUDE (_rn),
    CASE
        WHEN order_id IS NULL OR order_id = ''                                          THEN 'missing_key'
        WHEN _rn > 1                                                                    THEN 'duplicate_order'
        WHEN status NOT IN ('created','approved','invoiced','processing','shipped',
                            'delivered','unavailable','canceled')                       THEN 'invalid_status'
        WHEN purchased_at IS NULL                                                       THEN 'bad_purchase_timestamp'
        WHEN status = 'delivered' AND delivered_at IS NULL                              THEN 'delivered_without_delivery_date'
        WHEN customer_id NOT IN (SELECT customer_id FROM silver_customers)              THEN 'unknown_customer'
    END AS _reject_reason
FROM ranked;
