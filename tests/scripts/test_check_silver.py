"""Compares Distribution's silver tables with the cleaning specification."""

from __future__ import annotations

from datetime import date

import pytest

from check_silver import compare, expected_distribution


@pytest.fixture(scope="module")
def november():
    return expected_distribution(date(2025, 11, 30))


@pytest.fixture(scope="module")
def full_year():
    return expected_distribution(date(2025, 12, 31))


def test_expected_silver_only_holds_shipments_delivered_by_the_date(november, full_year):
    cleaned, _ = november
    assert cleaned
    assert max(row["ship_date"] for row in cleaned.values()) <= "2025-11-30"
    all_cleaned, _ = full_year
    in_november = {k for k, row in all_cleaned.items() if row["ship_date"] <= "2025-11-30"}
    assert set(cleaned) == in_november


def test_expected_quarantine_holds_only_injected_invalid_rows(november, full_year):
    _, quarantined = november
    _, all_quarantined = full_year
    assert quarantined
    assert set(quarantined) <= set(all_quarantined)
    assert all(key.startswith("SL-9") for key in all_quarantined)
    assert set(quarantined.values()) == {"non_positive_quantity"}


def test_expected_rows_use_the_string_form_the_warehouse_returns(november):
    row = next(iter(november[0].values()))
    assert set(row) == {"shipment_line_id", "shipment_id", "order_line_id", "sku",
                        "warehouse_id", "ship_date", "qty_shipped", "freight_cost"}
    assert row["freight_cost"].count(".") == 1 and len(row["freight_cost"].split(".")[1]) == 2


def row(key: str, **changes: str) -> dict[str, str]:
    base = {"shipment_line_id": key, "qty_shipped": "3", "freight_cost": "12.50"}
    return {**base, **changes}


def test_identical_tables_match():
    rows = {"SL-1": row("SL-1"), "SL-2": row("SL-2")}
    result = compare(rows, dict(rows))
    assert result == {"matches": True, "expected": 2, "actual": 2, "missing": 0,
                      "unexpected": 0, "different": 0, "examples": []}


def test_differences_are_counted_with_field_level_examples():
    expected = {"SL-1": row("SL-1"), "SL-2": row("SL-2"), "SL-3": row("SL-3")}
    actual = {"SL-1": row("SL-1"), "SL-2": row("SL-2", freight_cost="1250.00"),
              "SL-4": row("SL-4")}
    result = compare(expected, actual)
    assert result["matches"] is False
    assert (result["missing"], result["unexpected"], result["different"]) == (1, 1, 1)
    assert {"key": "SL-2", "problem": "different",
            "fields": {"freight_cost": {"expected": "12.50", "actual": "1250.00"}}} \
        in result["examples"]
    assert {"key": "SL-3", "problem": "missing"} in result["examples"]
    assert {"key": "SL-4", "problem": "unexpected"} in result["examples"]


def test_examples_are_capped():
    expected = {f"SL-{i}": row(f"SL-{i}") for i in range(50)}
    result = compare(expected, {}, limit=5)
    assert result["missing"] == 50
    assert len(result["examples"]) == 5
