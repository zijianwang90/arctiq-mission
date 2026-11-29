"""Data contract rules: published contracts are append-only."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from check_contract import (
    ContractError,
    compare_contract_sets,
    compatibility,
    conformance,
    data_check_sql,
    parse_contract,
)

ROOT = Path(__file__).resolve().parents[2]
SHIPMENTS_V1 = ROOT / "contracts" / "distribution" / "shipments_v1.yaml"


def contract(**changes) -> dict:
    base = {
        "name": "shipments_v1", "version": 1, "status": "published", "owner": "distribution",
        "object": "kestrel_distribution.shared.shipments_v1", "grain": ["shipment_line_id"],
        "columns": [
            {"name": "shipment_line_id", "type": "string", "nullable": False},
            {"name": "ship_date", "type": "date", "nullable": False},
            {"name": "freight_cost", "type": "decimal(12,2)", "nullable": False},
        ],
    }
    base.update(changes)
    return base


def text(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False)


def with_columns(*columns) -> dict:
    return contract(columns=list(columns))


SHIPMENT_ID = {"name": "shipment_line_id", "type": "string", "nullable": False}
SHIP_DATE = {"name": "ship_date", "type": "date", "nullable": False}
FREIGHT = {"name": "freight_cost", "type": "decimal(12,2)", "nullable": False}


# Parsing ------------------------------------------------------------------

def test_committed_shipments_contract_is_valid():
    parsed = parse_contract(SHIPMENTS_V1.read_text(encoding="utf-8"))
    assert parsed["status"] == "published"
    assert [c["name"] for c in parsed["columns"]][-1] == "freight_cost"


@pytest.mark.parametrize("broken", [
    {"columns": []},
    {"grain": ["missing_column"]},
    {"status": "draft-ish"},
    {"columns": [SHIPMENT_ID, SHIPMENT_ID]},
    {"columns": [{"name": "x", "type": "string"}]},
])
def test_invalid_contracts_are_rejected(broken):
    with pytest.raises(ContractError):
        parse_contract(text(contract(**broken)))


def test_types_are_normalised():
    parsed = parse_contract(text(with_columns(SHIPMENT_ID, {**FREIGHT, "type": "DECIMAL(12, 2)"})))
    assert parsed["columns"][1]["type"] == "decimal(12,2)"


# Compatibility with main ----------------------------------------------------

def test_identical_contract_is_compatible():
    assert compatibility(contract(), contract()) == []


def test_adding_a_column_is_compatible():
    new = with_columns(SHIPMENT_ID, SHIP_DATE, FREIGHT,
                       {"name": "carrier", "type": "string", "nullable": True})
    assert compatibility(contract(), new) == []


def test_renaming_a_column_breaks_the_contract_even_when_the_file_is_updated():
    renamed = with_columns(SHIPMENT_ID, SHIP_DATE, {**FREIGHT, "name": "freight_cost_usd"})
    problems = compatibility(contract(), renamed)
    assert any("freight_cost" in p and "removed" in p for p in problems)


def test_changing_a_type_breaks_the_contract():
    problems = compatibility(contract(), with_columns(SHIPMENT_ID, SHIP_DATE,
                                                      {**FREIGHT, "type": "double"}))
    assert problems == ["freight_cost: type changed from decimal(12,2) to double"]


def test_making_a_column_nullable_breaks_the_contract():
    problems = compatibility(contract(), with_columns(SHIPMENT_ID, SHIP_DATE,
                                                      {**FREIGHT, "nullable": True}))
    assert problems == ["freight_cost: changed from not nullable to nullable"]


def test_changing_the_grain_or_object_breaks_the_contract():
    problems = compatibility(contract(), contract(grain=["ship_date"],
                                                  object="kestrel_distribution.shared.other"))
    assert "grain changed from ['shipment_line_id'] to ['ship_date']" in problems
    assert any(p.startswith("object changed") for p in problems)


def test_draft_contracts_may_change_freely():
    draft = contract(status="draft")
    assert compatibility(draft, with_columns(SHIPMENT_ID)) == []


# Sets of contracts -------------------------------------------------------------

def test_deleting_a_published_contract_file_is_a_violation():
    base = {"contracts/distribution/shipments_v1.yaml": text(contract())}
    problems = compare_contract_sets(base, {})
    assert problems == {"contracts/distribution/shipments_v1.yaml": [
        "published contract shipments_v1 was removed"]}


def test_new_contract_files_are_accepted():
    head = {"contracts/distribution/shipments_v2.yaml": text(contract(name="shipments_v2"))}
    assert compare_contract_sets({}, head) == {}


def test_contract_sets_report_each_file():
    base = {"a.yaml": text(contract())}
    head = {"a.yaml": text(with_columns(SHIPMENT_ID, SHIP_DATE))}
    assert compare_contract_sets(base, head) == {"a.yaml": ["freight_cost: removed"]}


# Conformance of a built view ---------------------------------------------------

def test_view_matching_the_contract_conforms():
    columns = [("shipment_line_id", "string"), ("ship_date", "date"),
               ("freight_cost", "decimal(12,2)")]
    assert conformance(contract(), columns) == []


def test_view_with_a_renamed_column_does_not_conform():
    columns = [("shipment_line_id", "string"), ("ship_date", "date"),
               ("freight_cost_usd", "decimal(12,2)")]
    problems = conformance(contract(), columns)
    assert "freight_cost: missing from the view" in problems
    assert "freight_cost_usd: in the view but not in the contract" in problems


def test_view_type_mismatch_does_not_conform():
    columns = [("shipment_line_id", "string"), ("ship_date", "string"),
               ("freight_cost", "DECIMAL(12,2)")]
    assert conformance(contract(), columns) == ["ship_date: view type string, contract date"]


def test_data_check_counts_duplicates_and_nulls():
    sql = data_check_sql(contract(), "cat.shared_candidate.shipments_v1")
    assert "FROM cat.shared_candidate.shipments_v1" in sql
    assert "count(DISTINCT shipment_line_id)" in sql
    assert "count_if(freight_cost IS NULL)" in sql
