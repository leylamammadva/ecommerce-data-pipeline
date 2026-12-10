"""Run the whole pipeline: bronze -> silver -> gold -> quality, then write a JSON report."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime, timezone

import duckdb

from . import bronze, gold, quality, silver
from .config import Paths


def _timed(timings: dict, name: str, fn, *args):
    start = time.perf_counter()
    result = fn(*args)
    timings[name] = round(time.perf_counter() - start, 3)
    return result


def execute(paths: Paths) -> dict:
    """Run every stage and return the report (also written to reports/run_report.json)."""
    batch_id = uuid.uuid4().hex[:12]
    timings: dict[str, float] = {}
    con = duckdb.connect()  # in-memory: all durable state is the Parquet files, so reruns are idempotent

    loaded = _timed(timings, "bronze_seconds", bronze.run, paths, con, batch_id)
    silver_stats = _timed(timings, "silver_seconds", silver.run, paths, con)
    gold_counts = _timed(timings, "gold_seconds", gold.run, paths, con)
    checks = _timed(timings, "quality_seconds", quality.run, paths, con)

    failed_errors = [c for c in checks if not c["passed"] and c["severity"] == "error"]
    report = {
        "batch_id": batch_id,
        "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "failed" if failed_errors else "passed",
        "bronze_rows": loaded,
        "silver": silver_stats,
        "gold_rows": gold_counts,
        "checks": checks,
        "timings": timings,
    }
    paths.reports.mkdir(parents=True, exist_ok=True)
    (paths.reports / "run_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def run_pipeline(paths: Paths) -> int:
    """CLI wrapper: print a short summary, return a process exit code."""
    report = execute(paths)
    print(f"batch {report['batch_id']}  status: {report['status']}")
    for table, s in report["silver"].items():
        print(f"  silver.{table:<15} {s['input']:>6} in  {s['clean']:>6} clean  {s['rejected']:>4} rejected")
    for c in report["checks"]:
        if not c["passed"]:
            print(f"  [{c['severity'].upper()}] {c['name']}: {c['violations']} -> {c['description']}")
    passed = sum(c["passed"] for c in report["checks"])
    print(f"  checks: {passed}/{len(report['checks'])} passed   timings: {report['timings']}")
    return 1 if report["status"] == "failed" else 0
