"""Builds a read-only static copy of the presentation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from export_static import ExportError, build_site


def report(through: str, commit: str = "abc1234") -> dict:
    values = {"revenue": "1.00", "cogs": "0.50", "freight": "0.10", "gross_margin": "0.40"}
    return {"through": through, "commit": commit, "finished_at": "t",
            "months": [{"month": through[:7], "matches": True, "reported": values,
                        "reference": values}]}


@pytest.fixture
def evidence(tmp_path: Path) -> Path:
    folder = tmp_path / "evidence"
    folder.mkdir()
    (folder / "report-legacy-2025-11-30.json").write_text(json.dumps(report("2025-11-30")))
    (folder / "clock-all-2025-11-30.json").write_text(json.dumps(
        {"legacy_loader": "v1", "run_url": "https://dbc-secret.cloud.databricks.com/jobs/1"}))
    return folder


@pytest.fixture
def static(tmp_path: Path) -> Path:
    folder = tmp_path / "static"
    (folder / "js").mkdir(parents=True)
    (folder / "index.html").write_text("<h1>Kestrel</h1>")
    (folder / "js" / "app.js").write_text("main();")
    return folder


def build(evidence: Path, static: Path, out: Path, **options) -> dict:
    return build_site(evidence_dir=evidence, static_dir=static, out=out, commit="def5678",
                      exported_at="2026-11-30T10:00:00Z", **options)


def test_copies_the_page_and_writes_the_timeline(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    assert (out / "index.html").read_text() == "<h1>Kestrel</h1>"
    assert (out / "js" / "app.js").exists()
    timeline = json.loads((out / "data" / "timeline-legacy.json").read_text())
    assert [stop["date"] for stop in timeline["stops"]] == ["2025-11-30"]


def test_build_record_names_the_page_and_evidence_commits(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    assert json.loads((out / "data" / "build.json").read_text()) == {
        "read_only": True,
        "target": "recorded snapshot",
        "exported_at": "2026-11-30T10:00:00Z",
        "page_commit": "def5678",
        "evidence_commits": ["abc1234"],
        "stops": 1,
    }


def test_run_links_are_removed_by_default(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    text = (out / "data" / "timeline-legacy.json").read_text()
    assert "dbc-secret" not in text
    assert json.loads(text)["stops"][0]["run_url"] is None


def test_run_links_can_be_kept_on_request(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out, keep_run_links=True)
    assert "dbc-secret" in (out / "data" / "timeline-legacy.json").read_text()


def test_hosting_config_is_included_with_security_headers(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    config = json.loads((out / "staticwebapp.config.json").read_text())
    headers = config["globalHeaders"]
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_refuses_an_empty_timeline(static, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ExportError, match="No legacy timeline"):
        build(empty, static, tmp_path / "site")


def test_refuses_evidence_from_an_uncommitted_tree(evidence, static, tmp_path):
    (evidence / "report-legacy-2025-12-02.json").write_text(
        json.dumps(report("2025-12-02", commit="abc1234-dirty")))
    with pytest.raises(ExportError, match="uncommitted"):
        build(evidence, static, tmp_path / "site")
    build(evidence, static, tmp_path / "site", allow_dirty=True)


def test_rebuild_replaces_an_earlier_export(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    (out / "stale.txt").write_text("old")
    build(evidence, static, out)
    assert not (out / "stale.txt").exists()


def test_never_clears_a_folder_that_is_not_an_export(evidence, static, tmp_path):
    out = tmp_path / "important"
    out.mkdir()
    (out / "notes.txt").write_text("keep me")
    with pytest.raises(ExportError, match="not an earlier export"):
        build(evidence, static, out)
    assert (out / "notes.txt").read_text() == "keep me"


def test_refuses_a_page_built_from_an_uncommitted_tree(evidence, static, tmp_path):
    with pytest.raises(ExportError, match="page"):
        build_site(evidence_dir=evidence, static_dir=static, out=tmp_path / "site",
                   commit="def5678-dirty", exported_at="t")


def test_the_access_model_is_written_for_the_permissions_diagram(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    model = json.loads((out / "data" / "grants.json").read_text())
    assert len(model["objects"]) == 10


def test_the_platform_timeline_and_genie_results_are_written(evidence, static, tmp_path):
    out = tmp_path / "site"
    build(evidence, static, out)
    assert json.loads((out / "data" / "timeline-platform.json").read_text())["stops"] == []
    assert json.loads((out / "data" / "genie.json").read_text()) == {"main": None, "control": None}


def test_refuses_platform_evidence_from_an_uncommitted_tree(evidence, static, tmp_path):
    (evidence / "report-platform-2025-11-30.json").write_text(
        json.dumps(report("2025-11-30", commit="abc1234-dirty")))
    with pytest.raises(ExportError, match="uncommitted"):
        build(evidence, static, tmp_path / "site")
