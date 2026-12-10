from pipeline.generate import generate


def test_same_seed_gives_identical_data_and_manifest(tmp_path):
    first = generate(tmp_path / "a", orders=500, seed=7)
    second = generate(tmp_path / "b", orders=500, seed=7)
    assert first == second
    for csv in (tmp_path / "a").glob("*.csv"):
        assert csv.read_bytes() == (tmp_path / "b" / csv.name).read_bytes()


def test_different_seed_changes_the_data(tmp_path):
    generate(tmp_path / "a", orders=500, seed=1)
    generate(tmp_path / "b", orders=500, seed=2)
    assert (tmp_path / "a" / "olist_orders_dataset.csv").read_bytes() != (tmp_path / "b" / "olist_orders_dataset.csv").read_bytes()


def test_every_defect_type_is_injected(built):
    manifest = built["manifest"]
    for defect in ("duplicate_orders", "invalid_status", "missing_delivery_date", "negative_prices",
                   "orphan_items", "duplicate_reviews", "untidy_state"):
        assert manifest[defect] >= 3, defect
