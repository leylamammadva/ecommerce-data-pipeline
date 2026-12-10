"""Measure the pipeline at several sizes. Prints a Markdown table; nothing here is estimated.

    python scripts/benchmark.py 5000 50000 200000
"""

from __future__ import annotations

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.config import Paths  # noqa: E402
from pipeline.generate import generate  # noqa: E402
from pipeline.runner import execute  # noqa: E402


def main(sizes: list[int]) -> None:
    print("| orders | order_items rows | generate (s) | bronze (s) | silver (s) | gold (s) | quality (s) | total pipeline (s) | checks passed |")
    print("|---:|---:|---:|---:|---:|---:|---:|---:|---|")
    for n in sizes:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            start = time.perf_counter()
            generate(root / "raw", orders=n, seed=42)
            gen_s = time.perf_counter() - start
            report = execute(Paths(raw=root / "raw", warehouse=root / "wh", reports=root / "rep"))
            t = report["timings"]
            total = sum(t.values())
            passed = sum(c["passed"] for c in report["checks"])
            print(
                f"| {n:,} | {report['bronze_rows']['order_items']:,} | {gen_s:.1f} | {t['bronze_seconds']:.2f} | "
                f"{t['silver_seconds']:.2f} | {t['gold_seconds']:.2f} | {t['quality_seconds']:.2f} | {total:.2f} | "
                f"{passed}/{len(report['checks'])} |"
            )


if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:]] or [5000, 50000])
