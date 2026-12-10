CREATE OR REPLACE TEMP TABLE products_candidates AS
WITH typed AS (
    SELECT
        trim(product_id)                              AS product_id,
        nullif(trim(product_category_name), '')       AS category,
        try_cast(product_weight_g AS DOUBLE)          AS weight_g,
        try_cast(product_length_cm AS DOUBLE)         AS length_cm,
        try_cast(product_height_cm AS DOUBLE)         AS height_cm,
        try_cast(product_width_cm AS DOUBLE)          AS width_cm,
        try_cast(product_photos_qty AS INTEGER)       AS photos_qty,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/products.parquet')
)
SELECT *,
    CASE
        WHEN product_id IS NULL OR product_id = '' THEN 'missing_key'
        WHEN row_number() OVER (PARTITION BY product_id ORDER BY _ingested_at) > 1 THEN 'duplicate_product'
    END AS _reject_reason
FROM typed;
