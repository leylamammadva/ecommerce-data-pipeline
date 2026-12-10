"""Bronze layer: raw CSV -> Parquet, every column kept as text.

Nothing is cleaned here. The only things added are lineage columns, so a bad value in a
later layer can always be traced back to the file and batch it came from.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import duckdb

from .config import RAW_FILES, Paths

EXPECTED_COLUMNS = {
    "customers": ["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city", "customer_state"],
    "orders": [
        "order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_approved_at",
        "order_delivered_carrier_date", "order_delivered_customer_date", "order_estimated_delivery_date",
    ],
    "order_items": ["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price", "freight_value"],
    "order_payments": ["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"],
    "order_reviews": [
        "review_id", "order_id", "review_score", "review_comment_title", "review_comment_message",
        "review_creation_date", "review_answer_timestamp",
    ],
    "products": [
        "product_id", "product_category_name", "product_name_lenght", "product_description_lenght",
        "product_photos_qty", "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm",
    ],
    "sellers": ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
}


class SchemaError(Exception):
    """A raw file is missing or does not have the columns the pipeline relies on."""


def run(paths: Paths, con: duckdb.DuckDBPyConnection, batch_id: str | None = None) -> dict[str, int]:
    """Load every raw file into bronze. Returns rows loaded per table."""
    batch_id = batch_id or uuid.uuid4().hex[:12]
    ingested_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    paths.bronze.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    for filename, table in RAW_FILES.items():
        source = paths.raw / filename
        if not source.exists():
            raise SchemaError(f"missing raw file: {source}")

        # all_varchar keeps bad values (like 'teleported' or '-12.5') intact for silver to judge.
        rel = con.sql(f"SELECT * FROM read_csv('{source.as_posix()}', header = true, all_varchar = true)")
        missing = [c for c in EXPECTED_COLUMNS[table] if c not in rel.columns]
        if missing:
            raise SchemaError(f"{filename} is missing columns: {', '.join(missing)}")

        target = (paths.bronze / f"{table}.parquet").as_posix()
        columns = ", ".join(EXPECTED_COLUMNS[table])
        con.execute(
            f"""
            COPY (
                SELECT {columns},
                       '{filename}' AS _source_file,
                       '{batch_id}' AS _batch_id,
                       '{ingested_at}' AS _ingested_at
                FROM read_csv('{source.as_posix()}', header = true, all_varchar = true)
            ) TO '{target}' (FORMAT parquet)
            """
        )
        counts[table] = con.execute(f"SELECT count(*) FROM read_parquet('{target}')").fetchone()[0]
    return counts
