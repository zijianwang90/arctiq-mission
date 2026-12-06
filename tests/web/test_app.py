"""HTTP API for the presentation page."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from presentation.actions import ActionRunner
from presentation.app import create_app


def fake_executor(command):
    return 0, "ok\n"


@pytest.fixture
def evidence(tmp_path: Path) -> Path:
    record = {"through": "2025-11-30", "commit": "abc", "finished_at": "t", "months": [{
        "month": "2025-11", "matches": True,
        "reported": {"revenue": "1.00", "cogs": "0.50", "freight": "0.10", "gross_margin": "0.40"},
        "reference": {"revenue": "1.00", "cogs": "0.50", "freight": "0.10",
                      "gross_margin": "0.40"}}]}
    (tmp_path / "report-legacy-2025-11-30.json").write_text(json.dumps(record))
    return tmp_path


@pytest.fixture
def static(tmp_path: Path) -> Path:
    folder = tmp_path / "static"
    folder.mkdir()
    (folder / "index.html").write_text("<h1>Kestrel</h1>")
    return folder


def client(evidence: Path, static: Path, read_only: bool = False) -> TestClient:
    runner = ActionRunner(target="dev", profile=None, python="python", executor=fake_executor)
    return TestClient(create_app(evidence_dir=evidence, static_dir=static, runner=runner,
                                 read_only=read_only, target="dev"))


def test_health_reports_mode_and_target(evidence, static):
    assert client(evidence, static).get("/api/health").json() == {
        "read_only": False, "target": "dev"}


def test_legacy_timeline_is_served(evidence, static):
    body = client(evidence, static).get("/api/timeline/legacy").json()
    assert [stop["date"] for stop in body["stops"]] == ["2025-11-30"]


def test_unknown_system_timeline_is_not_found(evidence, static):
    assert client(evidence, static).get("/api/timeline/everything").status_code == 404


def test_page_is_served_at_the_root(evidence, static):
    response = client(evidence, static).get("/")
    assert response.status_code == 200
    assert "Kestrel" in response.text


def test_action_starts_and_can_be_polled(evidence, static):
    api = client(evidence, static)
    response = api.post("/api/actions/check_report", json={"through": "2025-11-30"})
    assert response.status_code == 202
    run_id = response.json()["id"]
    for _ in range(50):
        status = api.get(f"/api/actions/{run_id}").json()
        if status["state"] != "running":
            break
    assert status["state"] == "succeeded"


def test_invalid_action_parameters_are_rejected(evidence, static):
    response = client(evidence, static).post("/api/actions/advance_clock",
                                             json={"through": "yesterday"})
    assert response.status_code == 422
    assert "Not a date" in response.json()["detail"]


def test_unknown_run_is_not_found(evidence, static):
    assert client(evidence, static).get("/api/actions/nope").status_code == 404


def test_read_only_mode_refuses_every_action(evidence, static):
    api = client(evidence, static, read_only=True)
    assert api.get("/api/health").json()["read_only"] is True
    response = api.post("/api/actions/check_report", json={"through": "2025-11-30"})
    assert response.status_code == 403


def test_busy_runner_returns_conflict(evidence, static):
    import threading

    release = threading.Event()

    def slow(command):
        release.wait(5)
        return 0, ""

    runner = ActionRunner(target="dev", profile=None, python="python", executor=slow)
    api = TestClient(create_app(evidence_dir=evidence, static_dir=static, runner=runner,
                                read_only=False, target="dev"))
    assert api.post("/api/actions/check_report", json={"through": "2025-11-30"}).status_code == 202
    assert api.post("/api/actions/check_report", json={"through": "2025-11-30"}).status_code == 409
    release.set()


def test_grants_are_served_as_the_access_model(evidence, static):
    body = client(evidence, static).get("/api/grants").json()
    assert {p["key"] for p in body["principals"]} >= {"finance_engineers", "finance_analysts"}
    assert len(body["objects"]) == 10


def test_platform_timeline_is_served(evidence, static):
    assert client(evidence, static).get("/api/timeline/platform").json()["stops"] == []


def test_genie_results_are_served(evidence, static):
    assert client(evidence, static).get("/api/genie").json() == {"main": None, "control": None}


def test_page_files_are_revalidated_so_an_edit_shows_on_reload(evidence, static):
    (static / "app.js").write_text("export {};")
    app = client(evidence, static)
    for path in ("/", "/app.js"):
        assert app.get(path).headers["cache-control"] == "no-cache"


def terminal_client(evidence: Path, static: Path, opened: list, read_only: bool = False):
    runner = ActionRunner(target="dev", profile=None, python="python", executor=fake_executor)
    return TestClient(create_app(evidence_dir=evidence, static_dir=static, runner=runner,
                                 read_only=read_only, target="dev", terminal=opened.append))


def test_a_named_command_opens_in_the_terminal(evidence, static):
    opened: list = []
    response = terminal_client(evidence, static, opened).post("/api/terminal/check_permissions")
    assert response.status_code == 202
    assert "check_permissions.py" in response.json()["command"]
    assert len(opened) == 1 and opened[0][0] == "open"


def test_an_unknown_terminal_command_is_rejected(evidence, static):
    opened: list = []
    response = terminal_client(evidence, static, opened).post("/api/terminal/anything")
    assert response.status_code == 422
    assert opened == []


def test_a_read_only_page_opens_no_terminal(evidence, static):
    opened: list = []
    response = terminal_client(evidence, static, opened, read_only=True).post(
        "/api/terminal/check_permissions")
    assert response.status_code == 403
    assert opened == []
