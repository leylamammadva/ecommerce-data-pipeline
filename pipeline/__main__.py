"""Command line entry point: python -m pipeline <generate|run>."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import bronze
from .config import Paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pipeline", description="E-commerce medallion data pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="create a synthetic Olist-shaped dataset")
    gen.add_argument("--orders", type=int, default=5000)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--out", type=Path, default=Paths().raw)

    run = sub.add_parser("run", help="run bronze -> silver -> gold -> quality checks")
    run.add_argument("--raw", type=Path, default=Paths().raw)
    run.add_argument("--warehouse", type=Path, default=Paths().warehouse)
    run.add_argument("--reports", type=Path, default=Paths().reports)

    args = parser.parse_args(argv)

    if args.command == "generate":
        from .generate import generate

        print(json.dumps(generate(args.out, orders=args.orders, seed=args.seed), indent=2))
        return 0

    from .runner import run_pipeline

    return run_pipeline(Paths(raw=args.raw, warehouse=args.warehouse, reports=args.reports))


if __name__ == "__main__":
    sys.exit(main())
