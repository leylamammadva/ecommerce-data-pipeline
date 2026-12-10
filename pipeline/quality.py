"""Declarative data-quality checks.

Each check is a SQL query that counts violating rows. 0 means pass. A failed check with severity
"error" fails the run (non-zero exit); "warn" is reported but does not stop the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

from .config import Paths


@dataclass(frozen=True)
class Check:
    name: str
    layer: str
    severity: str  # "error" | "warn"
    description: str
    sql: str  # returns one number: how many rows violate the rule


def _silver(table: str) -> str:
    return f"read_parquet('{{silver}}/{table}.parquet')"


FACT = "read_parquet('{gold}/fct_orders/**/*.parquet', hive_partitioning = true)"

CHECKS: list[Check] = [
    # --- uniqueness -------------------------------------------------------------------------
    Check("orders_order_id_unique", "silver", "error", "order_id is unique",
          f"SELECT count(*) - count(DISTINCT order_id) FROM {_silver('orders')}"),
    Check("customers_customer_id_unique", "silver", "error", "customer_id is unique",
          f"SELECT count(*) - count(DISTINCT customer_id) FROM {_silver('customers')}"),
    Check("reviews_review_id_unique", "silver", "error", "review_id is unique (latest answer kept)",
          f"SELECT count(*) - count(DISTINCT review_id) FROM {_silver('order_reviews')}"),
    Check("items_key_unique", "silver", "error", "(order_id, item_seq) is unique",
          f"SELECT count(*) - count(DISTINCT (order_id, item_seq)) FROM {_silver('order_items')}"),
    # --- not null ---------------------------------------------------------------------------
    Check("orders_purchased_at_not_null", "silver", "error", "every order has a purchase timestamp",
          f"SELECT count(*) FROM {_silver('orders')} WHERE purchased_at IS NULL"),
    Check("delivered_orders_have_delivery_date", "silver", "error", "delivered orders carry a delivery date",
          f"SELECT count(*) FROM {_silver('orders')} WHERE status = 'delivered' AND delivered_at IS NULL"),
    # --- accepted values --------------------------------------------------------------------
    Check("orders_status_accepted", "silver", "error", "status is one of the known lifecycle states",
          f"SELECT count(*) FROM {_silver('orders')} WHERE status NOT IN "
          "('created','approved','invoiced','processing','shipped','delivered','unavailable','canceled')"),
    Check("items_price_positive", "silver", "error", "item price is greater than 0",
          f"SELECT count(*) FROM {_silver('order_items')} WHERE price <= 0"),
    Check("reviews_score_range", "silver", "error", "review score is between 1 and 5",
          f"SELECT count(*) FROM {_silver('order_reviews')} WHERE score NOT BETWEEN 1 AND 5"),
    Check("customers_state_format", "silver", "error", "state is two upper-case letters",
          f"SELECT count(*) FROM {_silver('customers')} WHERE NOT regexp_matches(state, '^[A-Z]{{2}}$')"),
    # --- referential integrity --------------------------------------------------------------
    Check("items_have_order", "silver", "error", "every item belongs to a clean order",
          f"SELECT count(*) FROM {_silver('order_items')} WHERE order_id NOT IN (SELECT order_id FROM {_silver('orders')})"),
    Check("payments_have_order", "silver", "error", "every payment belongs to a clean order",
          f"SELECT count(*) FROM {_silver('order_payments')} WHERE order_id NOT IN (SELECT order_id FROM {_silver('orders')})"),
    Check("reviews_have_order", "silver", "error", "every review belongs to a clean order",
          f"SELECT count(*) FROM {_silver('order_reviews')} WHERE order_id NOT IN (SELECT order_id FROM {_silver('orders')})"),
    Check("orders_have_customer", "silver", "error", "every order belongs to a known customer",
          f"SELECT count(*) FROM {_silver('orders')} WHERE customer_id NOT IN (SELECT customer_id FROM {_silver('customers')})"),
    # --- reconciliation ---------------------------------------------------------------------
    Check("orders_rows_reconcile", "bronze->silver", "error", "bronze rows = silver rows + rejected rows (orders)",
          f"SELECT abs((SELECT count(*) FROM read_parquet('{{bronze}}/orders.parquet')) - "
          f"(SELECT count(*) FROM {_silver('orders')}) - (SELECT count(*) FROM read_parquet('{{rejected}}/orders.parquet')))"),
    Check("items_rows_reconcile", "bronze->silver", "error", "bronze rows = silver rows + rejected rows (items)",
          f"SELECT abs((SELECT count(*) FROM read_parquet('{{bronze}}/order_items.parquet')) - "
          f"(SELECT count(*) FROM {_silver('order_items')}) - (SELECT count(*) FROM read_parquet('{{rejected}}/order_items.parquet')))"),
    Check("gold_orders_match_silver", "silver->gold", "error", "fct_orders has one row per silver order",
          f"SELECT abs((SELECT count(*) FROM {FACT}) - (SELECT count(*) FROM {_silver('orders')}))"),
    Check("gold_revenue_matches_silver", "silver->gold", "error",
          "delivered revenue in gold equals items + freight of delivered orders in silver (to the cent)",
          f"SELECT CASE WHEN abs((SELECT sum(items_total + freight_total) FROM {FACT} WHERE status = 'delivered') - "
          f"(SELECT sum(i.price + i.freight_value) FROM {_silver('order_items')} i "
          f"JOIN {_silver('orders')} o USING (order_id) WHERE o.status = 'delivered')) < 0.01 THEN 0 ELSE 1 END"),
    Check("daily_revenue_matches_fact", "silver->gold", "error", "mart_daily_revenue sums to the fact table",
          f"SELECT CASE WHEN abs((SELECT sum(gross_revenue) FROM read_parquet('{{gold}}/mart_daily_revenue.parquet')) - "
          f"(SELECT sum(items_total + freight_total) FROM {FACT} WHERE status = 'delivered')) < 0.01 THEN 0 ELSE 1 END"),
    # --- business sanity (warnings) ---------------------------------------------------------
    Check("payment_matches_items_plus_freight", "gold", "warn",
          "orders whose payments differ from items + freight by more than 1 cent",
          f"SELECT count(*) FROM {FACT} WHERE item_count > 0 AND abs(payment_total - (items_total + freight_total)) > 0.01"),
    Check("orders_without_items", "gold", "warn", "clean orders that have no item rows",
          f"SELECT count(*) FROM {FACT} WHERE item_count = 0"),
    Check("delivery_not_before_purchase", "silver", "warn", "orders delivered before they were purchased",
          f"SELECT count(*) FROM {_silver('orders')} WHERE delivered_at < purchased_at"),
]


def run(paths: Paths, con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Run every check and return one result dict per check."""
    results = []
    for check in CHECKS:
        sql = (
            check.sql.replace("{bronze}", paths.bronze.as_posix())
            .replace("{silver}", paths.silver.as_posix())
            .replace("{rejected}", paths.rejected.as_posix())
            .replace("{gold}", paths.gold.as_posix())
        )
        violations = int(con.execute(sql).fetchone()[0] or 0)
        results.append(
            {
                "name": check.name,
                "layer": check.layer,
                "severity": check.severity,
                "description": check.description,
                "violations": violations,
                "passed": violations == 0,
            }
        )
    return results
