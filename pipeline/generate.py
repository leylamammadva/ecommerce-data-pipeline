"""Generate a synthetic e-commerce dataset in the shape of the public Olist dataset.

The real Olist data needs a Kaggle login, so the repository ships a generator instead. The files
use Olist's table and column names, so the real CSVs can be dropped into the raw folder and the
pipeline runs on them unchanged.

The data is deterministic (fixed seed) and deliberately contains a known number of defects, so
that tests can check that every defect is caught:

    duplicate_orders         exact duplicate rows in orders
    orphan_items             order items whose order does not exist
    negative_prices          order items with a negative price
    invalid_status           orders with a status that is not allowed
    missing_delivery_date    delivered orders without a delivery date
    duplicate_reviews        two rows with the same review_id (the later answer must win)
    untidy_state             customer states in lower case or with spaces

    python -m pipeline generate --orders 5000
"""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

START = datetime(2017, 1, 1)
END = datetime(2018, 8, 31)

STATES = {
    "SP": ["sao paulo", "campinas", "santos"],
    "RJ": ["rio de janeiro", "niteroi"],
    "MG": ["belo horizonte", "uberlandia"],
    "RS": ["porto alegre", "caxias do sul"],
    "PR": ["curitiba", "londrina"],
    "BA": ["salvador", "feira de santana"],
    "SC": ["florianopolis", "joinville"],
    "PE": ["recife"],
}
CATEGORIES = ["beleza_saude", "informatica_acessorios", "esporte_lazer", "moveis_decoracao",
              "utilidades_domesticas", "brinquedos", "telefonia", "relogios_presentes",
              "cama_mesa_banho", "automotivo"]
PAYMENT_TYPES = ["credit_card", "boleto", "voucher", "debit_card"]
PAYMENT_WEIGHTS = [0.74, 0.19, 0.05, 0.02]
STATUSES = ["delivered", "shipped", "canceled", "unavailable", "invoiced", "processing", "approved"]
STATUS_WEIGHTS = [0.965, 0.011, 0.006, 0.006, 0.004, 0.004, 0.004]

FIELDS = {
    "olist_customers_dataset.csv": ["customer_id", "customer_unique_id", "customer_zip_code_prefix",
                                    "customer_city", "customer_state"],
    "olist_orders_dataset.csv": ["order_id", "customer_id", "order_status", "order_purchase_timestamp",
                                 "order_approved_at", "order_delivered_carrier_date",
                                 "order_delivered_customer_date", "order_estimated_delivery_date"],
    "olist_order_items_dataset.csv": ["order_id", "order_item_id", "product_id", "seller_id",
                                      "shipping_limit_date", "price", "freight_value"],
    "olist_order_payments_dataset.csv": ["order_id", "payment_sequential", "payment_type",
                                         "payment_installments", "payment_value"],
    "olist_order_reviews_dataset.csv": ["review_id", "order_id", "review_score", "review_comment_title",
                                        "review_comment_message", "review_creation_date",
                                        "review_answer_timestamp"],
    "olist_products_dataset.csv": ["product_id", "product_category_name", "product_name_lenght",
                                   "product_description_lenght", "product_photos_qty", "product_weight_g",
                                   "product_length_cm", "product_height_cm", "product_width_cm"],
    "olist_sellers_dataset.csv": ["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"],
}


def _hex_id(rng: random.Random) -> str:
    return f"{rng.getrandbits(128):032x}"


def _ts(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def generate(out_dir: Path, orders: int = 5000, seed: int = 42) -> dict:
    """Write the CSV files into out_dir and return a manifest of the injected defects."""
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    span_seconds = int((END - START).total_seconds())

    sellers = []
    for _ in range(max(10, orders // 100)):
        state = rng.choice(list(STATES))
        sellers.append({"seller_id": _hex_id(rng), "seller_zip_code_prefix": rng.randint(1000, 99999),
                        "seller_city": rng.choice(STATES[state]), "seller_state": state})

    products = []
    for _ in range(max(30, orders // 15)):
        products.append({
            "product_id": _hex_id(rng), "product_category_name": rng.choice(CATEGORIES),
            "product_name_lenght": rng.randint(20, 60), "product_description_lenght": rng.randint(100, 1500),
            "product_photos_qty": rng.randint(1, 6), "product_weight_g": rng.randint(100, 8000),
            "product_length_cm": rng.randint(10, 80), "product_height_cm": rng.randint(5, 50),
            "product_width_cm": rng.randint(8, 60),
        })
    product_price = {p["product_id"]: round(rng.lognormvariate(4.1, 0.8), 2) + 4 for p in products}

    n_people = max(10, int(orders / 1.03))
    people = [_hex_id(rng) for _ in range(n_people)]
    person_home = {}
    for person in people:
        state = rng.choice(list(STATES))
        person_home[person] = (state, rng.choice(STATES[state]), rng.randint(1000, 99999))

    customers, order_rows, items, payments, reviews = [], [], [], [], []
    for index in range(orders):
        person = people[index] if index < n_people else rng.choice(people)
        state, city, zip_prefix = person_home[person]
        customer_id = _hex_id(rng)
        customers.append({"customer_id": customer_id, "customer_unique_id": person,
                          "customer_zip_code_prefix": zip_prefix, "customer_city": city,
                          "customer_state": state})

        order_id = _hex_id(rng)
        purchase = START + timedelta(seconds=rng.randrange(span_seconds))
        status = rng.choices(STATUSES, STATUS_WEIGHTS)[0]
        approved = purchase + timedelta(hours=rng.randint(0, 20))
        carrier = approved + timedelta(days=rng.randint(1, 4))
        late = rng.random() < 0.08
        transit = rng.randint(3, 12)
        delivered = carrier + timedelta(days=transit + (rng.randint(5, 15) if late else 0))
        estimated = carrier + timedelta(days=transit + rng.randint(2, 8))
        if late:
            estimated = delivered - timedelta(days=rng.randint(1, 6))
        record = {
            "order_id": order_id, "customer_id": customer_id, "order_status": status,
            "order_purchase_timestamp": _ts(purchase),
            "order_approved_at": _ts(approved) if status not in ("canceled",) else "",
            "order_delivered_carrier_date": _ts(carrier) if status in ("delivered", "shipped") else "",
            "order_delivered_customer_date": _ts(delivered) if status == "delivered" else "",
            "order_estimated_delivery_date": _ts(estimated),
        }
        order_rows.append(record)

        total = 0.0
        for item_no in range(1, rng.choices([1, 2, 3], [0.8, 0.15, 0.05])[0] + 1):
            product = rng.choice(products)["product_id"]
            price = product_price[product]
            freight = round(rng.uniform(7, 40), 2)
            total += price + freight
            items.append({"order_id": order_id, "order_item_id": item_no, "product_id": product,
                          "seller_id": rng.choice(sellers)["seller_id"],
                          "shipping_limit_date": _ts(approved + timedelta(days=rng.randint(2, 6))),
                          "price": f"{price:.2f}", "freight_value": f"{freight:.2f}"})

        parts = rng.choices([1, 2], [0.95, 0.05])[0]
        remaining = round(total, 2)
        for seq in range(1, parts + 1):
            value = remaining if seq == parts else round(remaining * rng.uniform(0.3, 0.7), 2)
            remaining = round(remaining - value, 2)
            payments.append({"order_id": order_id, "payment_sequential": seq,
                             "payment_type": rng.choices(PAYMENT_TYPES, PAYMENT_WEIGHTS)[0],
                             "payment_installments": rng.choice([1, 1, 1, 2, 3, 6, 10]),
                             "payment_value": f"{value:.2f}"})

        if status == "delivered" and rng.random() < 0.98:
            weights = [0.03, 0.02, 0.08, 0.2, 0.67] if not late else [0.25, 0.15, 0.2, 0.2, 0.2]
            created = delivered + timedelta(days=rng.randint(0, 3))
            reviews.append({"review_id": _hex_id(rng), "order_id": order_id,
                            "review_score": rng.choices([1, 2, 3, 4, 5], weights)[0],
                            "review_comment_title": "", "review_comment_message": "",
                            "review_creation_date": _ts(created.replace(hour=0, minute=0, second=0)),
                            "review_answer_timestamp": _ts(created + timedelta(hours=rng.randint(1, 48)))})

    manifest = _inject_defects(rng, customers, order_rows, items, reviews)
    manifest.update({"seed": seed, "orders": orders, "customers": len(customers),
                     "sellers": len(sellers), "products": len(products)})

    tables = {
        "olist_customers_dataset.csv": customers, "olist_orders_dataset.csv": order_rows,
        "olist_order_items_dataset.csv": items, "olist_order_payments_dataset.csv": payments,
        "olist_order_reviews_dataset.csv": reviews, "olist_products_dataset.csv": products,
        "olist_sellers_dataset.csv": sellers,
    }
    for filename, rows in tables.items():
        with (out_dir / filename).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS[filename])
            writer.writeheader()
            writer.writerows(rows)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _inject_defects(rng, customers, order_rows, items, reviews) -> dict:
    """Damage a known number of rows. Counts scale with the size of the data (at least 3 each)."""
    n = len(order_rows)
    k = max(3, n // 500)
    manifest: dict[str, int] = {}

    # Keep every defect on a different order so that the counts do not overlap.
    pool = list(range(n))
    rng.shuffle(pool)

    def take(count):
        chosen, pool[:] = pool[:count], pool[count:]
        return chosen

    for i in take(k):
        order_rows.append(dict(order_rows[i]))
    manifest["duplicate_orders"] = k

    for i in take(k):
        order_rows[i]["order_status"] = "teleported"
    manifest["invalid_status"] = k

    delivered = [i for i in take(k * 4) if order_rows[i]["order_status"] == "delivered"][:k]
    for i in delivered:
        order_rows[i]["order_delivered_customer_date"] = ""
    manifest["missing_delivery_date"] = len(delivered)

    # Item defects must not touch orders that are rejected for another reason, otherwise the
    # expected counts would overlap.
    rejected_orders = {order_rows[i]["order_id"] for i in range(n) if order_rows[i]["order_status"] == "teleported"}
    eligible = [row for row in items if row["order_id"] not in rejected_orders]

    for row in rng.sample(eligible, k):
        row["price"] = f"-{abs(float(row['price'])):.2f}"
    manifest["negative_prices"] = k

    clean = [row for row in eligible if float(row["price"]) > 0]
    for _ in range(k):
        row = dict(rng.choice(clean))
        row["order_id"] = _hex_id(rng)
        items.append(row)
    manifest["orphan_items"] = k

    dup = rng.sample(range(len(reviews)), k)
    for i in dup:
        later = dict(reviews[i])
        later["review_score"] = 1
        later["review_answer_timestamp"] = _ts(
            datetime.strptime(reviews[i]["review_answer_timestamp"], "%Y-%m-%d %H:%M:%S") + timedelta(days=5))
        reviews.append(later)
    manifest["duplicate_reviews"] = k

    for row in rng.sample(customers, k):
        row["customer_state"] = f" {row['customer_state'].lower()} "
    manifest["untidy_state"] = k
    return manifest
