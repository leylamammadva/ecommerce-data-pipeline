"""Paths and names shared by every stage."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# Olist file name -> table name used inside the pipeline.
RAW_FILES = {
    "olist_customers_dataset.csv": "customers",
    "olist_orders_dataset.csv": "orders",
    "olist_order_items_dataset.csv": "order_items",
    "olist_order_payments_dataset.csv": "order_payments",
    "olist_order_reviews_dataset.csv": "order_reviews",
    "olist_products_dataset.csv": "products",
    "olist_sellers_dataset.csv": "sellers",
}


@dataclass(frozen=True)
class Paths:
    """Where each layer of the warehouse lives. Everything is plain Parquet and JSON."""

    raw: Path = Path("data/raw")
    warehouse: Path = Path("warehouse")
    reports: Path = Path("reports")

    @property
    def bronze(self) -> Path:
        return self.warehouse / "bronze"

    @property
    def silver(self) -> Path:
        return self.warehouse / "silver"

    @property
    def rejected(self) -> Path:
        return self.warehouse / "silver_rejected"

    @property
    def gold(self) -> Path:
        return self.warehouse / "gold"
