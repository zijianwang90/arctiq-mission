"""The documented cleaning rules recover the ground truth exactly."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date

from generator.cleaning import clean_shipments, normalise_sku, parse_ship_date

EXPECTED_KINDS = {
    "shipment_exact_replay",
    "shipment_stale_version",
    "ship_date_us_format",
    "ship_date_offset_timestamp",
    "freight_currency_string",
    "invalid_quantity_rows",
    "order_line_sku_formatting",
}


def test_every_defect_kind_is_present(generated):
    assert set(generated.manifest["defect_counts"]) == EXPECTED_KINDS
    assert all(count > 0 for count in generated.manifest["defect_counts"].values())


def test_cleaned_shipments_equal_truth(generated):
    cleaned, _ = clean_shipments(generated.events())
    # Silver names the currency; the truth file keeps the source's column name.
    truth = {row["shipment_line_id"]: {("freight_cost_usd" if name == "freight_cost" else name): value
                                       for name, value in row.items()}
             for row in generated.csv("truth/shipments.csv")}
    assert cleaned == truth


def test_quarantine_matches_defect_records(generated):
    _, quarantined = clean_shipments(generated.events())
    expected = {d["record_key"] for d in generated.csv("defects.csv")
                if d["outcome"] == "quarantined"}
    assert set(quarantined) == expected


def test_deduplication_removes_exactly_the_injected_rows(generated):
    events = generated.events()
    removed = len(events) - len({e["shipment_line_id"] for e in events})
    outcomes = Counter(d["outcome"] for d in generated.csv("defects.csv"))
    assert removed == outcomes["removed_by_deduplication"]


def test_recoverable_defects_parse_to_expected_values(generated):
    for defect in generated.csv("defects.csv"):
        if defect["field"] == "ship_date":
            assert parse_ship_date(defect["raw_value"]).isoformat() == defect["expected_value"]
        if defect["kind"] == "order_line_sku_formatting":
            assert defect["raw_value"] != defect["expected_value"]
            assert normalise_sku(defect["raw_value"]) == defect["expected_value"]


def test_order_line_skus_normalise_to_truth(generated):
    raw = generated.csv("raw/finance/order_lines")
    truth = generated.csv("truth/order_lines.csv")
    assert [normalise_sku(r["sku"]) for r in raw] == [t["sku"] for t in truth]


def test_offset_timestamps_cross_a_month_boundary(generated):
    """At least one timestamp lands in the previous month if read without UTC conversion."""
    crossing = [
        d for d in generated.csv("defects.csv")
        if d["kind"] == "ship_date_offset_timestamp"
        and date.fromisoformat(d["raw_value"][:10]).month
        != date.fromisoformat(d["expected_value"]).month
    ]
    assert crossing


def test_event_files_are_split_by_arrival_day(generated):
    for file in (generated.out / "raw/distribution/shipments").glob("*.jsonl"):
        with file.open(encoding="utf-8") as handle:
            assert {json.loads(line)["event_time"][:10] for line in handle} == {file.stem}
