"""Silver layer: typed, cleaned, de-duplicated tables. Rejected rows are quarantined, never dropped silently."""

from __future__ import annotations

from pathlib import Path

import duckdb

from .config import Paths

# Parents first: children check their foreign keys against the already-cleaned parents.
ORDER = ["customers", "sellers", "products", "orders", "order_items", "order_payments", "order_reviews"]
SQL_DIR = Path(__file__).parent / "sql" / "silver"


def _sql(name: str, paths: Paths) -> str:
    return (SQL_DIR / f"{name}.sql").read_text(encoding="utf-8").replace("{bronze}", paths.bronze.as_posix())


def run(paths: Paths, con: duckdb.DuckDBPyConnection) -> dict[str, dict]:
    """Build silver for every table. Returns {table: {input, clean, rejected, reasons}}."""
    paths.silver.mkdir(parents=True, exist_ok=True)
    paths.rejected.mkdir(parents=True, exist_ok=True)
    stats: dict[str, dict] = {}

    for table in ORDER:
        con.execute(_sql(table, paths))
        candidates = f"{table}_candidates"

        # Clean rows: drop helper columns, keep lineage.
        con.execute(
            f"CREATE OR REPLACE TEMP TABLE silver_{table} AS "
            f"SELECT * EXCLUDE (_reject_reason, _raw_state) FROM {candidates} WHERE _reject_reason IS NULL"
            if table in ("customers", "sellers")
            else f"CREATE OR REPLACE TEMP TABLE silver_{table} AS "
            f"SELECT * EXCLUDE (_reject_reason) FROM {candidates} WHERE _reject_reason IS NULL"
        )
        con.execute(f"COPY silver_{table} TO '{(paths.silver / f'{table}.parquet').as_posix()}' (FORMAT parquet)")

        # Quarantine: keep the whole offending row as JSON next to the reason.
        con.execute(
            f"COPY (SELECT _reject_reason AS reason, to_json(c) AS row_json FROM {candidates} c "
            f"WHERE _reject_reason IS NOT NULL) "
            f"TO '{(paths.rejected / f'{table}.parquet').as_posix()}' (FORMAT parquet)"
        )

        total = con.execute(f"SELECT count(*) FROM {candidates}").fetchone()[0]
        clean = con.execute(f"SELECT count(*) FROM silver_{table}").fetchone()[0]
        reasons = dict(
            con.execute(
                f"SELECT _reject_reason, count(*) FROM {candidates} "
                f"WHERE _reject_reason IS NOT NULL GROUP BY 1 ORDER BY 1"
            ).fetchall()
        )
        stats[table] = {"input": total, "clean": clean, "rejected": total - clean, "reasons": reasons}

    # Cleaning (not rejection): state codes that arrived untidy and were normalised.
    stats["customers"]["states_normalised"] = con.execute(
        "SELECT count(*) FROM customers_candidates WHERE _reject_reason IS NULL AND _raw_state <> state"
    ).fetchone()[0]
    return stats
