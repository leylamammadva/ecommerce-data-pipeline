"""Gold layer: business-ready tables built from silver with plain SQL."""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb

from .config import Paths

SQL_DIR = Path(__file__).parent / "sql" / "gold"
FACT = "fct_orders"
MARTS = ["mart_daily_revenue", "mart_customer_rfm", "mart_delivery_performance", "mart_payment_mix"]


def _query(name: str, paths: Paths) -> str:
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8").replace("{silver}", paths.silver.as_posix()).strip()


def run(paths: Paths, con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Build the fact table, then every mart from it. Returns row counts."""
    paths.gold.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    con.execute(f"CREATE OR REPLACE TEMP TABLE {FACT} AS {_query(FACT, paths)}")

    # The fact table is partitioned by purchase month so a month can be read without scanning the rest.
    fact_dir = paths.gold / FACT
    shutil.rmtree(fact_dir, ignore_errors=True)  # a month that vanished from the data must not linger
    con.execute(f"COPY {FACT} TO '{fact_dir.as_posix()}' (FORMAT parquet, PARTITION_BY (purchase_month), OVERWRITE_OR_IGNORE)")
    counts[FACT] = con.execute(f"SELECT count(*) FROM {FACT}").fetchone()[0]

    for mart in MARTS:
        target = (paths.gold / f"{mart}.parquet").as_posix()
        con.execute(f"COPY ({_query(mart, paths)}) TO '{target}' (FORMAT parquet)")
        counts[mart] = con.execute(f"SELECT count(*) FROM read_parquet('{target}')").fetchone()[0]
    return counts
