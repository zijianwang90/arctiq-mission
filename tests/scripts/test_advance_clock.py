from datetime import date

from advance_clock import evidence_name


def test_evidence_name_includes_the_system_so_runs_do_not_overwrite_each_other():
    assert evidence_name("legacy", date(2025, 12, 4)) == "clock-legacy-2025-12-04"
    assert evidence_name("platform", date(2025, 12, 4)) == "clock-platform-2025-12-04"
