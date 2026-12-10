-- Each silver file builds <table>_candidates: typed, cleaned rows plus _reject_reason (NULL = keep).
CREATE OR REPLACE TEMP TABLE customers_candidates AS
WITH typed AS (
    SELECT
        trim(customer_id)                          AS customer_id,
        trim(customer_unique_id)                   AS customer_unique_id,
        trim(customer_zip_code_prefix)             AS zip_code_prefix,
        lower(trim(customer_city))                 AS city,
        upper(trim(customer_state))                AS state,
        customer_state                             AS _raw_state,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/customers.parquet')
)
SELECT *,
    row_number() OVER (PARTITION BY customer_id ORDER BY _ingested_at) AS _rn,
    CASE
        WHEN customer_id IS NULL OR customer_id = ''                       THEN 'missing_key'
        WHEN row_number() OVER (PARTITION BY customer_id ORDER BY _ingested_at) > 1 THEN 'duplicate_customer'
    END AS _reject_reason
FROM typed;
