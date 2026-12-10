CREATE OR REPLACE TEMP TABLE sellers_candidates AS
WITH typed AS (
    SELECT
        trim(seller_id)                AS seller_id,
        trim(seller_zip_code_prefix)   AS zip_code_prefix,
        lower(trim(seller_city))       AS city,
        upper(trim(seller_state))      AS state,
        seller_state                   AS _raw_state,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/sellers.parquet')
)
SELECT *,
    CASE
        WHEN seller_id IS NULL OR seller_id = '' THEN 'missing_key'
        WHEN row_number() OVER (PARTITION BY seller_id ORDER BY _ingested_at) > 1 THEN 'duplicate_seller'
    END AS _reject_reason
FROM typed;
