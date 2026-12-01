"""The workspace contract gate: a candidate interface is checked before it is published."""

from __future__ import annotations

from pathlib import Path

import pytest

from contract_gate import (
    candidate_name,
    columns_sql,
    conformance,
    consumer_inputs,
    consumer_sql,
    data_check_sql,
    data_problems,
    render,
    report_diff_sql,
    run_gate,
)

ROOT = Path(__file__).resolve().parents[2]
VIEW_SQL = (ROOT / "src/distribution/shared/shipments_v1.sql").read_text(encoding="utf-8")
CONSUMER_SQL = (ROOT / "src/finance/consumer/month_end_margin.sql").read_text(encoding="utf-8")

CONTRACT = {
    "name": "shipments_v1", "status": "published", "grain": ["shipment_line_id"],
    "object": "kestrel_distribution.shared.shipments_v1",
    "columns": [
        {"name": "shipment_line_id", "type": "string", "nullable": False},
        {"name": "ship_date", "type": "date", "nullable": False},
        {"name": "freight_cost", "type": "decimal(12,2)", "nullable": False},
        {"name": "carrier", "type": "string", "nullable": True},
    ],
}
GOOD_COLUMNS = [["shipment_line_id", "string"], ["ship_date", "date"],
                ["freight_cost", "decimal(12,2)"], ["carrier", "string"]]


# Rendering --------------------------------------------------------------------

def test_render_replaces_every_placeholder():
    assert render("{prefix}cat.{silver_schema}.t", {"prefix": "dev_", "silver_schema": "silver"}) \
        == "dev_cat.silver.t"


def test_render_refuses_a_missing_placeholder():
    with pytest.raises(KeyError, match="shared_schema"):
        render("{prefix}cat.{shared_schema}.t", {"prefix": ""})


def test_published_view_sql_is_parameterised_by_schema():
    sql = render(VIEW_SQL, {"prefix": "", "silver_schema": "silver_candidate",
                            "shared_schema": "shared_candidate"})
    assert "kestrel_distribution.shared_candidate.shipments_v1" in sql
    assert "kestrel_distribution.silver_candidate.shipments" in sql
    assert "kestrel_distribution.silver_candidate.warehouses" in sql


def test_candidate_lives_next_to_the_published_view():
    assert candidate_name(CONTRACT, "dev_") == "dev_kestrel_distribution.shared_candidate.shipments_v1"


# Contract conformance -----------------------------------------------------------

def test_columns_come_from_information_schema_in_order():
    sql = columns_sql("dev_kestrel_distribution.shared_candidate.shipments_v1")
    assert "FROM dev_kestrel_distribution.information_schema.columns" in sql
    assert "table_schema = 'shared_candidate'" in sql
    assert "table_name = 'shipments_v1'" in sql
    assert "ORDER BY ordinal_position" in sql


def test_view_matching_the_contract_conforms():
    assert conformance(CONTRACT, GOOD_COLUMNS) == []


def test_view_with_a_renamed_column_does_not_conform():
    columns = [["shipment_line_id", "string"], ["ship_date", "date"],
               ["freight_cost_usd", "decimal(12,2)"], ["carrier", "string"]]
    problems = conformance(CONTRACT, columns)
    assert "freight_cost: missing from the view" in problems
    assert "freight_cost_usd: in the view but not in the contract" in problems


def test_view_type_mismatch_does_not_conform():
    columns = [["shipment_line_id", "string"], ["ship_date", "string"],
               ["freight_cost", "DECIMAL(12, 2)"], ["carrier", "string"]]
    assert conformance(CONTRACT, columns) == ["ship_date: view type string, contract date"]


# Data checks ------------------------------------------------------------------

def test_data_check_counts_rows_keys_and_nulls_of_required_columns():
    sql = data_check_sql(CONTRACT, "cat.shared_candidate.shipments_v1")
    assert "count(DISTINCT shipment_line_id)" in sql
    assert "count_if(freight_cost IS NULL)" in sql
    assert "carrier IS NULL" not in sql
    assert sql.endswith("FROM cat.shared_candidate.shipments_v1")


def test_clean_data_has_no_problems():
    # Rows from the SQL API arrive as strings.
    assert data_problems(CONTRACT, ["100", "100", "0", "0", "0"]) == []


def test_duplicates_nulls_and_empty_views_are_problems():
    assert data_problems(CONTRACT, [100, 98, 0, 0, 7]) == [
        "2 rows share a grain key (shipment_line_id)",
        "freight_cost: 7 null values in a non-nullable column",
    ]
    assert data_problems(CONTRACT, [0, 0, 0, 0, 0]) == ["the candidate has no rows"]


# Finance's consumer query -------------------------------------------------------

def test_consumer_query_is_finance_month_end_margin_over_the_interface():
    sql = consumer_sql(CONSUMER_SQL, "", "x.shared_candidate.shipments_v1")
    assert "FROM x.shared_candidate.shipments_v1 AS s" in sql
    assert "kestrel_finance.silver.order_lines" in sql
    assert "GROUP BY" in sql


def test_report_diff_compares_both_directions():
    sql = report_diff_sql(CONSUMER_SQL, "", "c.s.candidate", "c.s.published")
    assert sql.count("EXCEPT ALL") == 2
    assert "c.s.candidate" in sql and "c.s.published" in sql


# The gate as a whole ------------------------------------------------------------

class FakeWorkspace:
    """Answers the gate's statements in order of the checks."""

    def __init__(self, *, columns=GOOD_COLUMNS, data=(100, 100, 0, 0, 0), unmatched=0,
                 published_unmatched=0, published=True, diff=(0, 0, 33), build_error=None,
                 diff_error=None, missing=()):
        self.missing = set(missing)
        self.columns, self.data, self.unmatched = columns, data, unmatched
        self.published_unmatched = published_unmatched
        self.published, self.diff, self.build_error = published, diff, build_error
        self.diff_error = diff_error
        self.statements: list[str] = []

    def __call__(self, statement: str) -> list[list]:
        self.statements.append(statement)
        if statement.startswith("CREATE OR REPLACE VIEW"):
            if self.build_error:
                raise RuntimeError(self.build_error)
            return []
        if "information_schema.columns" in statement:
            return self.columns
        if "information_schema.tables" in statement:
            name = statement.split("table_name = '")[1].split("'")[0]
            if name in self.missing:
                return [[0]]
            if name == "shipments_v1":
                return [[1 if self.published else 0]]
            return [[1]]
        if "count(DISTINCT" in statement:
            return [list(self.data)]
        if "EXCEPT ALL" in statement:
            if self.diff_error:
                raise RuntimeError(self.diff_error)
            return [list(self.diff)]
        if "unmatched" in statement:
            if "shared_candidate" in statement:
                return [[33, self.unmatched]]
            if self.diff_error:
                raise RuntimeError(self.diff_error)
            return [[33, self.published_unmatched]]
        raise AssertionError(f"Unexpected statement: {statement}")


def gate(workspace: FakeWorkspace) -> dict:
    return run_gate(workspace, contract=CONTRACT, view_sql=VIEW_SQL, consumer=CONSUMER_SQL,
                    prefix="", silver_schema="silver_candidate")


def test_a_conforming_candidate_with_an_unchanged_report_passes():
    workspace = FakeWorkspace()
    result = gate(workspace)
    assert result["passed"] is True
    assert result["problems"] == []
    assert result["candidate"] == "kestrel_distribution.shared_candidate.shipments_v1"
    assert result["published"] == "kestrel_distribution.shared.shipments_v1"
    assert result["report"] == {"rows": 33, "only_candidate": 0, "only_published": 0}
    assert "silver_candidate.shipments" in workspace.statements[0]


def test_a_renamed_public_column_fails_before_any_data_check():
    renamed = [["shipment_line_id", "string"], ["ship_date", "date"],
               ["freight_cost_usd", "decimal(12,2)"], ["carrier", "string"]]
    workspace = FakeWorkspace(columns=renamed)
    result = gate(workspace)
    assert result["passed"] is False
    assert "freight_cost: missing from the view" in result["problems"]
    assert not any("count(DISTINCT" in s for s in workspace.statements)


def test_a_candidate_that_cannot_be_built_fails():
    result = gate(FakeWorkspace(build_error="UNRESOLVED_COLUMN freight_cost"))
    assert result["passed"] is False
    assert result["problems"] == ["the candidate view could not be built: "
                                  "UNRESOLVED_COLUMN freight_cost"]


def test_a_changed_month_end_report_fails():
    result = gate(FakeWorkspace(diff=(3, 3, 33)))
    assert result["passed"] is False
    assert result["problems"] == ["Finance's month-end report would change: 3 of 33 rows differ"]


def test_a_candidate_that_adds_lines_finance_cannot_match_fails():
    result = gate(FakeWorkspace(unmatched=4, published_unmatched=1))
    assert result["problems"] == [
        "4 candidate lines match no Finance order line or product, against 1 "
        "in the published version"]


def test_lines_finance_has_not_loaded_yet_do_not_fail_the_gate():
    # When the clock moves, Distribution refreshes before Finance, so new
    # shipments have no Finance order line yet in either version. Only lines
    # the change itself leaves unmatched are a problem.
    result = gate(FakeWorkspace(unmatched=2570, published_unmatched=2570))
    assert result["passed"] is True
    assert result["unmatched"] == {"candidate": 2570, "published": 2570}


def test_without_a_published_version_every_unmatched_line_fails():
    result = gate(FakeWorkspace(published=False, unmatched=3))
    assert result["problems"] == ["3 candidate lines match no Finance order line or product"]


def test_without_a_published_version_the_report_comparison_is_skipped():
    workspace = FakeWorkspace(published=False)
    result = gate(workspace)
    assert result["passed"] is True
    assert result["report"] == "skipped: no published version yet"
    assert not any("EXCEPT ALL" in s for s in workspace.statements)


def test_a_published_view_that_no_longer_binds_does_not_block_its_repair():
    # After an internal rename merges, the pipeline renames the silver column
    # before the publish task updates the view, so the old view cannot be read.
    # The pull request's gate already compared the report with the working view.
    result = gate(FakeWorkspace(diff_error="UNRESOLVED_COLUMN s.freight_cost"))
    assert result["passed"] is True
    assert result["report"] == ("skipped: the published version could not be read: "
                                "UNRESOLVED_COLUMN s.freight_cost")


def test_an_unreadable_published_view_still_requires_the_other_checks():
    result = gate(FakeWorkspace(diff_error="UNRESOLVED_COLUMN", unmatched=2))
    assert result["passed"] is False


def test_consumer_inputs_are_the_tables_the_finance_query_reads():
    assert consumer_inputs(CONSUMER_SQL, "dev_") == [
        "dev_kestrel_finance.silver.order_lines", "dev_kestrel_finance.silver.products"]


def test_the_first_publication_before_finance_has_built_skips_the_consumer_check():
    # A clean rebuild publishes shipments_v1 before Finance's pipeline, which
    # reads it, has created its tables. No Finance report exists to break yet.
    workspace = FakeWorkspace(published=False, missing={"order_lines", "products"})
    result = gate(workspace)
    assert result["passed"] is True
    assert result["report"] == ("skipped: no published version yet, and Finance has not built "
                                "kestrel_finance.silver.order_lines, "
                                "kestrel_finance.silver.products")
    assert not any("unmatched" in s for s in workspace.statements)


def test_the_first_publication_still_checks_the_contract_and_data():
    result = gate(FakeWorkspace(published=False, missing={"order_lines"}, data=(0, 0, 0, 0, 0)))
    assert result["problems"] == ["the candidate has no rows"]


def test_missing_finance_tables_fail_once_a_version_is_published():
    result = gate(FakeWorkspace(missing={"order_lines"}))
    assert result["passed"] is False
    assert result["problems"] == [
        "Finance's inputs are missing: kestrel_finance.silver.order_lines"]
