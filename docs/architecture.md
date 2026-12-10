# Architecture

```mermaid
flowchart LR
    RAW[("data/raw<br/>7 Olist CSV files")] --> B
    subgraph W["warehouse (Parquet)"]
        B["bronze<br/>raw text + lineage"] --> S["silver<br/>typed, cleaned, deduplicated"]
        S --> G["gold<br/>fct_orders + 4 marts"]
        S -.rejected rows.-> Q[("silver_rejected<br/>reason + original row")]
    end
    S --> DQ{{"quality checks<br/>22 SQL rules"}}
    G --> DQ
    DQ --> R[["reports/run_report.json"]]
```

## Layers

| Layer | Contents | Rule |
|---|---|---|
| bronze | The CSVs as Parquet, every column text, plus `_source_file`, `_batch_id`, `_ingested_at` | Never fix anything here. A bad value must be visible exactly as it arrived. |
| silver | Typed, trimmed, de-duplicated tables | A row is either clean or quarantined with a reason. Nothing is dropped silently. |
| silver_rejected | One Parquet file per table: `reason`, `row_json` | Lets you answer "why is order X missing?" |
| gold | `fct_orders` (partitioned by purchase month) and four marts | Built from silver with plain SQL files. |

## Why quarantine instead of delete

Counting is the contract: for every table `bronze rows = silver rows + rejected rows`. The
`*_rows_reconcile` checks enforce it, so a bug that loses rows fails the run.

Rejection cascades down foreign keys. An order that is rejected (for example an invalid status) takes
its items, payments and reviews with it, labelled `parent_order_rejected`, so silver never contains a
child without a parent.

## Rerunning

Each run reads only `data/raw` and rewrites every Parquet file, using an in-memory DuckDB connection.
The partitioned fact table folder is deleted before writing, so a month that disappears from the data
does not linger. A test runs the pipeline twice and compares the results.

## Data-quality rules

Checks live in [`pipeline/quality.py`](../pipeline/quality.py). Each is one SQL query that counts
violations. `error` checks fail the run (exit code 1); `warn` checks are reported only.

Families: uniqueness, not-null, accepted values, referential integrity, bronze-to-silver row
reconciliation, silver-to-gold revenue reconciliation (to the cent), and business sanity warnings.

The tests include checks that must fail: they copy the warehouse, break it on purpose (a duplicated
order, an orphan item, drifted prices) and assert that the matching rule reports it.

## Moving to a different engine

All transformations are SQL files in [`pipeline/sql/`](../pipeline/sql). The Python only loads them,
substitutes layer paths and writes Parquet. Moving to Spark SQL or Databricks would mean replacing a
few DuckDB-specific functions (`try_cast`, `read_parquet`, `to_json`, `date_diff`), not rewriting the
logic. This has **not** been done or tested here.
