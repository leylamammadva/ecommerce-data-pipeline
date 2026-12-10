-- A review can be answered twice. We keep the latest answer for each review_id.
CREATE OR REPLACE TEMP TABLE order_reviews_candidates AS
WITH typed AS (
    SELECT
        trim(review_id)                                  AS review_id,
        trim(order_id)                                   AS order_id,
        try_cast(review_score AS INTEGER)                AS score,
        nullif(trim(review_comment_message), '')         AS comment_message,
        try_cast(review_creation_date AS TIMESTAMP)      AS created_at,
        try_cast(review_answer_timestamp AS TIMESTAMP)   AS answered_at,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/order_reviews.parquet')
),
ranked AS (
    SELECT *, row_number() OVER (PARTITION BY review_id ORDER BY answered_at DESC NULLS LAST) AS _rn FROM typed
)
SELECT * EXCLUDE (_rn),
    CASE
        WHEN score IS NULL OR score NOT BETWEEN 1 AND 5                                      THEN 'invalid_score'
        WHEN _rn > 1                                                                         THEN 'superseded_review'
        WHEN order_id NOT IN (SELECT order_id FROM read_parquet('{bronze}/orders.parquet'))  THEN 'orphan_order'
        WHEN order_id NOT IN (SELECT order_id FROM silver_orders)                            THEN 'parent_order_rejected'
    END AS _reject_reason
FROM ranked;
