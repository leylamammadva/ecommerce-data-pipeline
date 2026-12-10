CREATE OR REPLACE TEMP TABLE order_items_candidates AS
WITH typed AS (
    SELECT
        trim(order_id)                          AS order_id,
        try_cast(order_item_id AS INTEGER)      AS item_seq,
        trim(product_id)                        AS product_id,
        trim(seller_id)                         AS seller_id,
        try_cast(shipping_limit_date AS TIMESTAMP) AS shipping_limit_at,
        try_cast(price AS DOUBLE)               AS price,
        try_cast(freight_value AS DOUBLE)       AS freight_value,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/order_items.parquet')
)
SELECT *,
    CASE
        WHEN price IS NULL OR price <= 0                                                    THEN 'non_positive_price'
        WHEN freight_value IS NULL OR freight_value < 0                                     THEN 'negative_freight'
        WHEN order_id NOT IN (SELECT order_id FROM read_parquet('{bronze}/orders.parquet')) THEN 'orphan_order'
        WHEN order_id NOT IN (SELECT order_id FROM silver_orders)                           THEN 'parent_order_rejected'
        WHEN product_id NOT IN (SELECT product_id FROM silver_products)                     THEN 'unknown_product'
        WHEN seller_id NOT IN (SELECT seller_id FROM silver_sellers)                        THEN 'unknown_seller'
        WHEN row_number() OVER (PARTITION BY order_id, item_seq ORDER BY _ingested_at) > 1  THEN 'duplicate_item'
    END AS _reject_reason
FROM typed;
