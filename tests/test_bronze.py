import csv

import duckdb
import pytest

from pipeline import bronze
from pipeline.config import RAW_FILES, Paths


def test_bronze_keeps_every_raw_row(built, con):
    paths = built["paths"]
    for filename, table in RAW_FILES.items():
        with open(paths.raw / filename, encoding="utf-8", newline="") as handle:
            expected = sum(1 for _ in csv.DictReader(handle))
        got = con.execute(f"SELECT count(*) FROM read_parquet('{(paths.bronze / f'{table}.parquet').as_posix()}')").fetchone()[0]
        assert got == expected, table


def test_bronze_adds_lineage_columns_and_keeps_bad_values_untouched(built, con):
    target = (built["paths"].bronze / "orders.parquet").as_posix()
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM read_parquet('{target}')").fetchall()]
    assert {"_source_file", "_batch_id", "_ingested_at"} <= set(cols)
    bad = con.execute(f"SELECT count(*) FROM read_parquet('{target}') WHERE order_status = 'teleported'").fetchone()[0]
    assert bad == built["manifest"]["invalid_status"]


def test_missing_raw_file_is_reported(tmp_path, con):
    with pytest.raises(bronze.SchemaError, match="missing raw file"):
        bronze.run(Paths(raw=tmp_path, warehouse=tmp_path / "w"), con)


def test_missing_column_is_reported(built, tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    for f in built["paths"].raw.glob("*.csv"):
        (raw / f.name).write_bytes(f.read_bytes())
    path = raw / "olist_orders_dataset.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace("order_status", "status")
    path.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(bronze.SchemaError, match="order_status"):
        bronze.run(Paths(raw=raw, warehouse=tmp_path / "w"), duckdb.connect())
