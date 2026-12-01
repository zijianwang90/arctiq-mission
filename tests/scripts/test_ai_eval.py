"""The Genie evaluation set: reference answers from the ground truth, and answer checking."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from ai_eval import (
    check_answer,
    load_questions,
    margin_lines,
    reference_answer,
)

ROOT = Path(__file__).resolve().parents[2]
QUESTIONS = ROOT / "tests" / "ai_eval" / "questions.yaml"


@pytest.fixture(scope="module")
def lines():
    return margin_lines()


# Reference answers ------------------------------------------------------------

def test_total_revenue_matches_the_full_year_report(lines):
    assert reference_answer(lines, {"measure": "revenue"}) == {"value": Decimal("56879101.56")}


def test_total_gross_margin_matches_the_full_year_report(lines):
    assert reference_answer(lines, {"measure": "gross_margin"}) == \
        {"value": Decimal("21686529.63")}


def test_breakdowns_sum_to_the_total(lines):
    rows = reference_answer(lines, {"measure": "revenue", "by": "region"})["rows"]
    assert set(rows) == {"East", "South", "Central", "West"}
    assert sum(rows.values()) == Decimal("56879101.56")


def test_filters_restrict_the_lines(lines):
    march = reference_answer(lines, {"measure": "revenue", "filter": {"month": "2025-03"}})
    q1 = reference_answer(lines, {"measure": "revenue", "filter": {"quarter": "2025-Q1"}})
    assert Decimal(0) < march["value"] < q1["value"]


def test_margin_percentage_is_a_ratio_of_sums_not_an_average(lines):
    answer = reference_answer(lines, {"measure": "margin_pct", "filter": {"region": "West"}})
    west = [line for line in lines if line["region"] == "West"]
    margin = sum(line["gross_margin"] for line in west)
    revenue = sum(line["revenue"] for line in west)
    assert answer["value"] == (Decimal(margin) / Decimal(revenue)).quantize(Decimal("0.0001"))


def test_pick_returns_the_extreme_label_and_its_value(lines):
    answer = reference_answer(lines, {"measure": "revenue", "by": "month", "pick": "top"})
    rows = reference_answer(lines, {"measure": "revenue", "by": "month"})["rows"]
    assert answer == {"answer": max(rows, key=rows.get), "value": max(rows.values())}


def test_unknown_measures_and_dimensions_are_rejected(lines):
    with pytest.raises(ValueError):
        reference_answer(lines, {"measure": "profit"})
    with pytest.raises(ValueError):
        reference_answer(lines, {"measure": "revenue", "by": "colour"})


# The committed evaluation set ---------------------------------------------------

def test_the_evaluation_set_has_eight_to_ten_distinct_questions():
    questions = load_questions(QUESTIONS)
    assert 8 <= len(questions) <= 10
    assert len({q["id"] for q in questions}) == len(questions)


def test_committed_expected_answers_equal_the_reference(lines):
    # The expected values are written out so a reader can see them; this test
    # keeps them equal to the calculation from the ground truth.
    for question in load_questions(QUESTIONS):
        assert question["expected"] == reference_answer(lines, question["reference"]), \
            question["id"]


# Checking Genie's answers -------------------------------------------------------

RESULT = {"columns": ["region", "gross_margin"],
          "rows": [["Central", "100.00"], ["East", "250.50"]]}


def test_a_single_value_matches_any_cell_within_tolerance():
    expected = {"value": Decimal("250.50")}
    assert check_answer(expected, RESULT, tolerance="0.01")["passed"]
    assert not check_answer({"value": Decimal("251")}, RESULT, tolerance="0.01")["passed"]


def test_a_percentage_may_be_returned_as_a_fraction_or_as_percent():
    result = {"columns": ["margin_pct"], "rows": [["38.12"]]}
    assert check_answer({"value": Decimal("0.3812")}, result, tolerance="0.0001",
                        percent=True)["passed"]
    result = {"columns": ["margin_pct"], "rows": [["0.381234"]]}
    assert check_answer({"value": Decimal("0.3812")}, result, tolerance="0.0001",
                        percent=True)["passed"]


def test_rows_need_every_label_with_its_value():
    expected = {"rows": {"Central": Decimal("100"), "East": Decimal("250.50")}}
    assert check_answer(expected, RESULT, tolerance="0.01")["passed"]
    missing = {"rows": {"Central": Decimal("100"), "West": Decimal("7")}}
    outcome = check_answer(missing, RESULT, tolerance="0.01")
    assert not outcome["passed"]
    assert outcome["reason"] == "West: no row with this label and value"


def test_a_picked_label_must_be_in_the_first_row():
    assert check_answer({"answer": "Central", "value": Decimal("100")}, RESULT,
                        tolerance="0.01")["passed"]
    outcome = check_answer({"answer": "East", "value": Decimal("250.50")}, RESULT,
                           tolerance="0.01")
    assert not outcome["passed"]
    assert "first row" in outcome["reason"]


def test_no_result_table_fails():
    outcome = check_answer({"value": Decimal("1")}, None, tolerance="0.01")
    assert outcome == {"passed": False, "reason": "Genie returned no query result"}


def test_questions_file_is_plain_yaml():
    data = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    assert {"id", "question", "reference", "expected"} <= set(data["questions"][0])


# Reading Genie's responses ------------------------------------------------------

def test_answer_parts_take_the_query_and_text_attachments():
    from run_ai_eval import answer_parts

    message = {"status": "COMPLETED", "attachments": [
        {"query": {"query": "SELECT 1"}, "attachment_id": "a1"},
        {"text": {"content": "Revenue was $1."}},
        {"suggested_questions": {"questions": ["x"]}, "attachment_id": "a2"}]}
    assert answer_parts(message) == {"status": "COMPLETED", "sql": "SELECT 1",
                                     "text": "Revenue was $1.", "attachment_id": "a1"}


def test_a_failed_message_keeps_its_error():
    from run_ai_eval import answer_parts

    parts = answer_parts({"status": "FAILED", "error": {"error": "no warehouse"}})
    assert parts["sql"] is None and parts["error"] == "no warehouse"


def test_result_table_reads_columns_and_rows():
    from run_ai_eval import result_table

    response = {"statement_response": {
        "manifest": {"schema": {"columns": [{"name": "total_revenue"}]}},
        "result": {"data_array": [["56879101.56"]]}}}
    assert result_table(response) == {"columns": ["total_revenue"], "rows": [["56879101.56"]]}
