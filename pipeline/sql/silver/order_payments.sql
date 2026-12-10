CREATE OR REPLACE TEMP TABLE order_payments_candidates AS
WITH typed AS (
    SELECT
        trim(order_id)                              AS order_id,
        try_cast(payment_sequential AS INTEGER)     AS payment_seq,
        lower(trim(payment_type))                   AS payment_type,
        try_cast(payment_installments AS INTEGER)   AS installments,
        try_cast(payment_value AS DOUBLE)           AS payment_value,
        _batch_id, _ingested_at
    FROM read_parquet('{bronze}/order_payments.parquet')
)
SELECT *,
    CASE
        WHEN payment_value IS NULL OR payment_value < 0                                      THEN 'negative_payment'
        WHEN payment_type NOT IN ('credit_card','boleto','voucher','debit_card','not_defined') THEN 'invalid_payment_type'
        WHEN order_id NOT IN (SELECT order_id FROM read_parquet('{bronze}/orders.parquet'))  THEN 'orphan_order'
        WHEN order_id NOT IN (SELECT order_id FROM silver_orders)                            THEN 'parent_order_rejected'
        WHEN row_number() OVER (PARTITION BY order_id, payment_seq ORDER BY _ingested_at) > 1 THEN 'duplicate_payment'
    END AS _reject_reason
FROM typed;
