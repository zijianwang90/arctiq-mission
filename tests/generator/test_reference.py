"""Reference answers reconcile with an independent recalculation from the files."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal

from generator.cleaning import normalise_sku


def cents(value: str) -> int:
    return int(Decimal(value) * 100)


def test_report_totals_match_a_recalculation_from_files(generated):
    lines = {r["order_line_id"]: r for r in generated.csv("truth/order_lines.csv")}
    products = {r["sku"]: r for r in generated.csv("raw/finance/products.csv")}
    regions = {r["warehouse_id"]: r["region"]
               for r in generated.csv("raw/distribution/warehouses.csv")}

    expected: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    for shipment in generated.csv("truth/shipments.csv"):
        line = lines[shipment["order_line_id"]]
        product = products[line["sku"]]
        qty = int(shipment["qty_shipped"])
        cell = expected[(shipment["ship_date"][:7], regions[shipment["warehouse_id"]],
                         product["category"])]
        cell[0] += qty * cents(line["unit_price"])
        cell[1] += qty * cents(product["standard_unit_cost"])
        cell[2] += cents(shipment["freight_cost"])

    reported = {(r["month"], r["region"], r["category"]):
                [cents(r["revenue"]), cents(r["cogs"]), cents(r["freight"])]
                for r in generated.csv("reference/month_end_margin.csv")}
    assert reported == dict(expected)


def test_margin_identity_and_monthly_rollup(generated):
    rows = generated.csv("reference/month_end_margin.csv")
    for row in rows:
        margin = cents(row["revenue"]) - cents(row["cogs"]) - cents(row["freight"])
        assert cents(row["gross_margin"]) == margin
    by_month = Counter()
    for row in rows:
        by_month[row["month"]] += cents(row["revenue"])
    monthly = {r["month"]: cents(r["revenue"]) for r in generated.csv("reference/monthly_totals.csv")}
    assert monthly == dict(by_month)
    annual = sum(monthly.values())
    assert cents(generated.manifest["annual_totals"]["revenue"]) == annual


def test_shipments_are_consistent_with_orders(generated):
    lines = {r["order_line_id"]: r for r in generated.csv("truth/order_lines.csv")}
    shipments = generated.csv("truth/shipments.csv")
    assert len({s["shipment_line_id"] for s in shipments}) == len(shipments)

    shipped = Counter()
    for shipment in shipments:
        line = lines[shipment["order_line_id"]]  # every shipment joins an order line
        assert shipment["sku"] == line["sku"]
        assert line["order_date"] <= shipment["ship_date"] <= "2025-12-31"
        shipped[shipment["order_line_id"]] += int(shipment["qty_shipped"])
    for order_line_id, qty in shipped.items():
        assert qty == int(lines[order_line_id]["qty_ordered"])


def test_raw_finance_inputs_join_after_cleaning(generated):
    skus = {r["sku"] for r in generated.csv("raw/finance/products.csv")}
    for row in generated.csv("raw/finance/order_lines"):
        assert normalise_sku(row["sku"]) in skus
        date.fromisoformat(row["order_date"])


def test_reference_as_of_a_date_only_counts_earlier_shipments(generated):
    from datetime import date

    from generator.reference import month_end_margin, monthly_totals
    from generator.rng import Rng
    from generator.settings import load_settings
    from generator.truth import build_truth

    settings = load_settings()
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    full = {row.month: row for row in monthly_totals(month_end_margin(truth))}
    partial = {row.month: row for row in monthly_totals(month_end_margin(truth, date(2025, 12, 10)))}
    assert all(partial[m] == full[m] for m in full if m < "2025-12")
    expected_freight = sum(s.freight_cents for s in truth.shipments
                           if date(2025, 12, 1) <= s.ship_date <= date(2025, 12, 10))
    assert partial["2025-12"].freight_cents == expected_freight
