"""Builds the legacy timeline that the presentation steps through."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from presentation.timeline import TimelineError, legacy_timeline


def month(name: str, reported: dict, reference: dict) -> dict:
    measures = ("revenue", "cogs", "freight", "gross_margin")
    return {
        "month": name,
        "matches": all(reported[m] == reference[m] for m in measures),
        "reported": reported,
        "reference": reference,
    }


NOV = {"revenue": "100.00", "cogs": "60.00", "freight": "5.00", "gross_margin": "35.00"}
DEC_REFERENCE = {"revenue": "50.00", "cogs": "30.00", "freight": "4.00", "gross_margin": "16.00"}
DEC_SILENT = {"revenue": "50.00", "cogs": "30.00", "freight": None, "gross_margin": "20.00"}


def write(folder: Path, name: str, record: dict) -> None:
    (folder / f"{name}.json").write_text(json.dumps(record), encoding="utf-8")


def report(through: str, months: list[dict]) -> dict:
    return {"step": f"report-legacy-{through}", "system": "legacy", "through": through,
            "commit": "abc1234", "finished_at": "2026-11-29T13:00:00Z", "months": months}


def clock(system: str, through: str, loader: str, url: str) -> dict:
    return {"step": f"clock-{system}-{through}", "through": through, "systems": ["legacy"],
            "legacy_loader": loader, "run_url": url}


@pytest.fixture
def evidence(tmp_path: Path) -> Path:
    write(tmp_path, "report-legacy-2025-11-30", report("2025-11-30", [month("2025-11", NOV, NOV)]))
    write(tmp_path, "clock-all-2025-11-30", clock("all", "2025-11-30", "v1", "https://run/1"))
    write(tmp_path, "report-legacy-2025-12-04", report("2025-12-04", [
        month("2025-11", NOV, NOV), month("2025-12", DEC_SILENT, DEC_REFERENCE)]))
    write(tmp_path, "clock-legacy-2025-12-04", clock("legacy", "2025-12-04", "v2", "https://run/2"))
    write(tmp_path, "rebuild", {"step": "rebuild"})  # unrelated evidence is ignored
    return tmp_path


def test_stops_are_ordered_by_business_date(evidence):
    stops = legacy_timeline(evidence)["stops"]
    assert [stop["date"] for stop in stops] == ["2025-11-30", "2025-12-04"]


def test_stop_reports_the_current_month_and_its_status(evidence):
    baseline, incident = legacy_timeline(evidence)["stops"]
    assert baseline["current_month"] == "2025-11"
    assert baseline["status"] == "matches"
    assert incident["current_month"] == "2025-12"
    assert incident["status"] == "silent_error"


def test_freight_gap_treats_a_null_report_value_as_zero(evidence):
    incident = legacy_timeline(evidence)["stops"][1]
    assert incident["headline"] == {
        "reported_freight": None,
        "reference_freight": "4.00",
        "freight_gap": "4.00",
        "margin_overstatement": "4.00",
        "errors_raised": 0,
    }


def test_baseline_headline_has_no_gap(evidence):
    baseline = legacy_timeline(evidence)["stops"][0]
    assert baseline["headline"]["freight_gap"] == "0.00"
    assert baseline["headline"]["margin_overstatement"] == "0.00"


def test_stop_links_the_delivery_run_and_loader(evidence):
    baseline, incident = legacy_timeline(evidence)["stops"]
    assert (baseline["loader"], baseline["run_url"]) == ("v1", "https://run/1")
    assert (incident["loader"], incident["run_url"]) == ("v2", "https://run/2")


def test_stop_keeps_every_month_for_the_ledger(evidence):
    incident = legacy_timeline(evidence)["stops"][1]
    assert [m["month"] for m in incident["months"]] == ["2025-11", "2025-12"]
    assert incident["evidence"] == {"commit": "abc1234", "finished_at": "2026-11-29T13:00:00Z"}


def test_stop_without_a_clock_record_has_no_loader(evidence):
    (evidence / "clock-legacy-2025-12-04.json").unlink()
    incident = legacy_timeline(evidence)["stops"][1]
    assert incident["loader"] is None and incident["run_url"] is None


def test_missing_evidence_folder_gives_an_empty_timeline(tmp_path):
    assert legacy_timeline(tmp_path / "absent") == {"system": "legacy", "stops": []}


def test_malformed_record_is_reported_with_its_file_name(evidence):
    (evidence / "report-legacy-2025-12-06.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(TimelineError, match="report-legacy-2025-12-06.json"):
        legacy_timeline(evidence)
