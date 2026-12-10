import shutil

import duckdb

from pipeline import quality
from pipeline.config import Paths
from pipeline.runner import execute


def test_pipeline_passes_all_error_checks(built):
    assert built["report"]["status"] == "passed"
    failing = [c["name"] for c in built["report"]["checks"] if c["severity"] == "error" and not c["passed"]]
    assert failing == []


def test_warning_flags_orders_left_without_items(built):
    check = next(c for c in built["report"]["checks"] if c["name"] == "orders_without_items")
    assert check["severity"] == "warn"
    # every item of these orders had a negative price, so all of them were quarantined
    assert check["violations"] == built["manifest"]["negative_prices"]


def test_fact_table_is_partitioned_by_month(built):
    months = [p.name for p in (built["paths"].gold / "fct_orders").iterdir() if p.is_dir()]
    assert months and all(m.startswith("purchase_month=") for m in months)


def test_rfm_scores_are_in_range_and_segments_cover_everyone(built, con):
    path = (built["paths"].gold / "mart_customer_rfm.parquet").as_posix()
    n, lo, hi, nulls = con.execute(
        f"SELECT count(*), min(least(r_score, f_score, m_score)), max(greatest(r_score, f_score, m_score)), "
        f"count(*) FILTER (WHERE segment IS NULL) FROM read_parquet('{path}')"
    ).fetchone()
    assert n > 0 and lo >= 1 and hi <= 5 and nulls == 0


def test_rerun_gives_identical_results(built, tmp_path):
    first = built["report"]
    second = execute(built["paths"])
    assert second["gold_rows"] == first["gold_rows"]
    assert {t: (s["clean"], s["rejected"]) for t, s in second["silver"].items()} == \
           {t: (s["clean"], s["rejected"]) for t, s in first["silver"].items()}


def test_report_file_is_written(built):
    assert (built["paths"].reports / "run_report.json").exists()


def _checks_on_copy(built, tmp_path, mutate):
    """Copy the warehouse, break it with `mutate(con, paths)`, run the checks on the copy."""
    copy = tmp_path / "wh"
    shutil.copytree(built["paths"].warehouse, copy)
    paths = Paths(raw=built["paths"].raw, warehouse=copy, reports=tmp_path / "r")
    con = duckdb.connect()
    mutate(con, paths)
    return {c["name"]: c for c in quality.run(paths, con)}


def test_checks_catch_a_duplicate_order(built, tmp_path):
    def mutate(con, paths):
        f = (paths.silver / "orders.parquet").as_posix()
        con.execute(f"COPY (SELECT * FROM read_parquet('{f}') UNION ALL SELECT * FROM read_parquet('{f}') LIMIT 1000000) TO '{f}.new' (FORMAT parquet)")
        shutil.move(f + ".new", f)

    results = _checks_on_copy(built, tmp_path, mutate)
    assert not results["orders_order_id_unique"]["passed"]
    assert not results["orders_rows_reconcile"]["passed"]


def test_checks_catch_an_orphan_item(built, tmp_path):
    def mutate(con, paths):
        f = (paths.silver / "order_items.parquet").as_posix()
        con.execute(f"COPY (SELECT * REPLACE ('missing-order' AS order_id) FROM read_parquet('{f}') ORDER BY 1 LIMIT 1) TO '{f}.one' (FORMAT parquet)")
        con.execute(f"COPY (SELECT * FROM read_parquet('{f}') UNION ALL SELECT * FROM read_parquet('{f}.one')) TO '{f}.new' (FORMAT parquet)")
        shutil.move(f + ".new", f)

    results = _checks_on_copy(built, tmp_path, mutate)
    assert not results["items_have_order"]["passed"]


def test_checks_catch_revenue_drift_between_silver_and_gold(built, tmp_path):
    def mutate(con, paths):
        f = (paths.silver / "order_items.parquet").as_posix()
        con.execute(f"COPY (SELECT * REPLACE (price + 1 AS price) FROM read_parquet('{f}')) TO '{f}.new' (FORMAT parquet)")
        shutil.move(f + ".new", f)

    results = _checks_on_copy(built, tmp_path, mutate)
    assert not results["gold_revenue_matches_silver"]["passed"]
