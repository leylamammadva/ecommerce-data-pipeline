# E-commerce data pipeline

[![ci](https://github.com/leylamammadva/ecommerce-data-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/leylamammadva/ecommerce-data-pipeline/actions/workflows/ci.yml)

A small, tested **bronze → silver → gold** pipeline in Python and SQL (DuckDB + Parquet). It takes
raw e-commerce files in the shape of the public [Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
dataset, rejects bad rows with a recorded reason, builds business tables, and checks its own output.

The point of the project is not the marts. It is what happens to **bad data**: every defect is
caught, counted, explained, and verified by a test.

## What it does

```
data/raw (7 CSV)  →  bronze  →  silver  →  gold (fct_orders + 4 marts)
                                   ↓
                          silver_rejected (reason + original row)
                                   ↓
                  22 data-quality checks → reports/run_report.json
```

* **Bronze** – CSV to Parquet, all columns kept as text, plus `_source_file`, `_batch_id`, `_ingested_at`.
  Fails early if a file or a required column is missing.
* **Silver** – typed, trimmed, de-duplicated. Invalid rows go to `silver_rejected` with a reason instead of disappearing.
* **Gold** – `fct_orders` (partitioned by purchase month), `mart_daily_revenue`, `mart_customer_rfm`,
  `mart_delivery_performance`, `mart_payment_mix`. Plain SQL in [`pipeline/sql/`](pipeline/sql).
* **Quality** – 22 SQL checks (uniqueness, not-null, accepted values, referential integrity,
  row-count reconciliation, silver↔gold revenue to the cent). Errors fail the run with exit code 1.

Design notes: [docs/architecture.md](docs/architecture.md).

## Run it

```bash
pip install -r requirements.txt
python -m pipeline generate --orders 5000     # synthetic data in data/raw
python -m pipeline run                        # bronze → silver → gold → checks
```

With Docker:

```bash
docker build -t ecommerce-data-pipeline .
docker run --rm -v "$PWD/data:/app/data" ecommerce-data-pipeline generate --orders 5000
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/warehouse:/app/warehouse" -v "$PWD/reports:/app/reports" ecommerce-data-pipeline run
```

Tests: `pip install -r requirements-dev.txt && python -m pytest` (25 tests, about 4 s).

## Defects the generator injects, and what the pipeline does

The generator ([`pipeline/generate.py`](pipeline/generate.py)) is deterministic (same seed, same bytes)
and writes `manifest.json` with the exact number of each defect it planted. Tests compare the
pipeline's counts to that manifest.

| Injected defect | Result in the pipeline | Reason recorded |
|---|---|---|
| duplicate orders | one copy kept | `duplicate_order` |
| order status `teleported` | quarantined | `invalid_status` |
| delivered order with no delivery date | quarantined | `delivered_without_delivery_date` |
| item with negative price | quarantined | `non_positive_price` |
| item pointing at a missing order | quarantined | `orphan_order` |
| review answered twice | latest answer kept | `superseded_review` |
| state written `" sp "` | cleaned, not rejected | counted as `states_normalised` |

A run on 5,000 orders (30 rejected orders, 42 rejected items, 21 payments, 26 reviews) ends with:

```
silver.orders            5010 in    4980 clean    30 rejected
silver.order_items       6266 in    6224 clean    42 rejected
checks: 20/22 passed
  [WARN] payment_matches_items_plus_freight: 2
  [WARN] orders_without_items: 8
```

The two warnings are real consequences, not noise: when an item is quarantined for a negative price,
its order stays but loses that item, so the order can have no items or a payment that no longer
matches. The pipeline reports it instead of hiding it.

## Measured speed

`python scripts/benchmark.py 5000 50000 200000`, on a 12-core AMD laptop running Windows, DuckDB 2.0.1, Python 3.14:

| orders | order_items rows | generate (s) | bronze (s) | silver (s) | gold (s) | quality (s) | total pipeline (s) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 5,000 | 6,266 | 0.3 | 0.36 | 0.23 | 0.09 | 0.09 | 0.77 |
| 50,000 | 62,607 | 3.0 | 0.74 | 0.72 | 0.27 | 0.18 | 1.91 |
| 200,000 | 250,664 | 12.5 | 1.24 | 1.63 | 0.70 | 0.37 | 3.93 |

One machine, one run each, no tuning. This shows the pipeline scales roughly linearly at this size;
it says nothing about distributed workloads.

## Limitations (read before relying on this)

* **Synthetic data.** The real Olist CSVs need a Kaggle login, so I generated data with the same file
  and column names. Real files placed in `data/raw` should run unchanged, but **I have not run them**.
  Real data will have defects this generator does not model.
* **Single machine.** DuckDB runs in-process. This is not Spark, and it was **not run on Databricks**.
  The transformations are SQL files so a port is realistic, but it is untested.
* **Batch only**, full reload each run. No incremental loads, no streaming, no scheduler.
* **Rules are hard-coded** for this schema (accepted statuses, payment types). They are not read from configuration.
* Docker is verified in CI, not on my own machine.

## Layout

```
pipeline/   bronze.py silver.py gold.py quality.py runner.py generate.py __main__.py
pipeline/sql/silver, pipeline/sql/gold     the transformations as SQL files
tests/      25 tests, including checks that must fail on deliberately broken data
scripts/    benchmark.py
docs/       architecture.md
```

## License

MIT
