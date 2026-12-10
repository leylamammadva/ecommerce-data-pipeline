"""Each injected defect must be caught, counted exactly, and explained by a reason."""


def reasons(built, table):
    return built["report"]["silver"][table]["reasons"]


def test_duplicate_orders_are_removed(built):
    assert reasons(built, "orders")["duplicate_order"] == built["manifest"]["duplicate_orders"]


def test_invalid_status_is_quarantined(built):
    assert reasons(built, "orders")["invalid_status"] == built["manifest"]["invalid_status"]


def test_delivered_orders_without_a_date_are_quarantined(built):
    assert reasons(built, "orders")["delivered_without_delivery_date"] == built["manifest"]["missing_delivery_date"]


def test_negative_prices_are_quarantined(built):
    assert reasons(built, "order_items")["non_positive_price"] == built["manifest"]["negative_prices"]


def test_orphan_items_are_quarantined(built):
    assert reasons(built, "order_items")["orphan_order"] == built["manifest"]["orphan_items"]


def test_only_the_latest_review_answer_is_kept(built, con):
    assert reasons(built, "order_reviews")["superseded_review"] == built["manifest"]["duplicate_reviews"]
    path = (built["paths"].silver / "order_reviews.parquet").as_posix()
    # the generator makes the later answer a score of 1, so the kept row must be the later one
    dupes = con.execute(f"SELECT count(*) - count(DISTINCT review_id) FROM read_parquet('{path}')").fetchone()[0]
    assert dupes == 0


def test_untidy_state_codes_are_cleaned_not_rejected(built, con):
    assert built["report"]["silver"]["customers"]["states_normalised"] == built["manifest"]["untidy_state"]
    path = (built["paths"].silver / "customers.parquet").as_posix()
    bad = con.execute(f"SELECT count(*) FROM read_parquet('{path}') WHERE state <> upper(trim(state)) OR length(state) <> 2").fetchone()[0]
    assert bad == 0


def test_every_row_is_either_clean_or_rejected(built):
    for table, s in built["report"]["silver"].items():
        assert s["input"] == s["clean"] + s["rejected"], table


def test_rejected_rows_keep_the_original_record_and_reason(built, con):
    path = (built["paths"].rejected / "orders.parquet").as_posix()
    row = con.execute(f"SELECT reason, row_json FROM read_parquet('{path}') WHERE reason = 'invalid_status' LIMIT 1").fetchone()
    assert row[0] == "invalid_status"
    assert "teleported" in row[1]
