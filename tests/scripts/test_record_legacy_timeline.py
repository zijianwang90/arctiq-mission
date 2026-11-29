from datetime import date
from pathlib import Path

from record_legacy_timeline import INCIDENT_STOPS, rehearsal_plan, stale_evidence


def test_plan_rebuilds_then_records_a_baseline_and_each_incident_stop():
    plan = rehearsal_plan(target="dev", profile="arctiq-free")
    scripts = [step[0] for step in plan]
    assert scripts[:3] == ["rebuild.py", "advance_clock.py", "check_report.py"]
    assert scripts[3:] == ["advance_clock.py", "check_report.py"] * len(INCIDENT_STOPS)
    assert all(step[-4:] == ["--target", "dev", "--profile", "arctiq-free"] for step in plan)


def test_rebuild_is_clean_and_the_baseline_uses_loader_v1_for_both_systems():
    rebuild, baseline, check = rehearsal_plan(target="dev", profile=None)[:3]
    assert "--clean" in rebuild
    assert baseline[1:7] == ["--through", "2025-11-30", "--system", "all", "--legacy-loader", "v1"]
    assert check[1:5] == ["--system", "legacy", "--through", "2025-11-30"]


def test_incident_stops_use_loader_v2_on_the_legacy_system_only():
    plan = rehearsal_plan(target="dev", profile=None)[3:]
    for stop, (advance, check) in zip(INCIDENT_STOPS, zip(plan[::2], plan[1::2])):
        assert advance[1:7] == ["--through", stop.isoformat(), "--system", "legacy",
                                "--legacy-loader", "v2"]
        assert check[1:5] == ["--system", "legacy", "--through", stop.isoformat()]


def test_incident_stops_run_from_the_rename_to_the_discovery():
    assert INCIDENT_STOPS[0] > date(2025, 12, 1)
    assert INCIDENT_STOPS[-1] == date(2025, 12, 10)
    assert list(INCIDENT_STOPS) == sorted(INCIDENT_STOPS)


def test_profile_is_omitted_when_not_given():
    assert all("--profile" not in step for step in rehearsal_plan(target="ci", profile=None))


def test_stale_evidence_selects_only_timeline_records(tmp_path: Path):
    for name in ("clock-2025-11-30.json", "clock-legacy-2025-12-04.json",
                 "report-legacy-2025-12-04.json", "rebuild.json", "notes.txt"):
        (tmp_path / name).write_text("{}", encoding="utf-8")
    assert sorted(p.name for p in stale_evidence(tmp_path)) == [
        "clock-2025-11-30.json", "clock-legacy-2025-12-04.json", "report-legacy-2025-12-04.json"]


def test_stale_evidence_of_a_missing_folder_is_empty(tmp_path: Path):
    assert stale_evidence(tmp_path / "absent") == []
