"""Runs whitelisted demo scripts for the page, one at a time."""

from __future__ import annotations

import threading

import pytest

from presentation.actions import ActionBusy, ActionError, ActionRunner, build_command


class FakeExecutor:
    """Records commands; optionally blocks until released, to test concurrency."""

    def __init__(self, returncode: int = 0, output: str = "done\n", block: bool = False):
        self.commands: list[list[str]] = []
        self.returncode, self.output = returncode, output
        self.release = threading.Event()
        if not block:
            self.release.set()

    def __call__(self, command: list[str]) -> tuple[int, str]:
        self.commands.append(command)
        self.release.wait(timeout=5)
        return self.returncode, self.output


def runner(executor: FakeExecutor, profile: str | None = "arctiq-free") -> ActionRunner:
    return ActionRunner(target="dev", profile=profile, executor=executor, python="python")


# Command building --------------------------------------------------------

def test_advance_clock_command_carries_validated_parameters():
    command = build_command("advance_clock", {"through": "2025-12-04", "system": "legacy",
                                              "legacy_loader": "v2"},
                            target="dev", profile="arctiq-free", python="python")
    assert command[1].endswith("scripts/advance_clock.py")
    assert command[2:] == ["--through", "2025-12-04", "--system", "legacy",
                           "--legacy-loader", "v2", "--target", "dev", "--profile", "arctiq-free"]


def test_check_report_command():
    command = build_command("check_report", {"through": "2025-12-04"}, target="dev",
                            profile=None, python="python")
    assert command[2:] == ["--system", "legacy", "--through", "2025-12-04", "--target", "dev"]


@pytest.mark.parametrize("name, params", [
    ("drop_tables", {}),
    ("advance_clock", {"through": "2025-13-40"}),
    ("advance_clock", {"through": "2025-12-04; rm -rf /"}),
    ("advance_clock", {"through": "2025-12-04", "system": "everything"}),
    ("advance_clock", {"through": "2025-12-04", "legacy_loader": "v3"}),
    ("advance_clock", {}),
    ("check_report", {"through": "2025-12-04", "extra": "x"}),
])
def test_unknown_actions_and_invalid_parameters_are_rejected(name, params):
    with pytest.raises(ActionError):
        build_command(name, params, target="dev", profile=None, python="python")


def test_defaults_apply_for_optional_parameters():
    command = build_command("advance_clock", {"through": "2025-12-04"}, target="dev",
                            profile=None, python="python")
    assert command[2:8] == ["--through", "2025-12-04", "--system", "legacy",
                            "--legacy-loader", "v1"]


# Running -----------------------------------------------------------------

def test_successful_run_reports_its_state_and_output():
    executor = FakeExecutor(output="line 1\nline 2\n")
    actions = runner(executor)
    run_id = actions.start("check_report", {"through": "2025-12-04"})
    status = actions.wait(run_id)
    assert status["state"] == "succeeded"
    assert status["action"] == "check_report"
    assert status["output"] == "line 1\nline 2\n"
    assert status["finished_at"] is not None
    assert len(executor.commands) == 1


def test_failed_run_is_reported_as_failed():
    actions = runner(FakeExecutor(returncode=1, output="SQL failed\n"))
    status = actions.wait(actions.start("check_report", {"through": "2025-12-04"}))
    assert status["state"] == "failed"
    assert "SQL failed" in status["output"]


def test_executor_exception_is_reported_as_failed():
    def broken(command):
        raise OSError("databricks not found")

    actions = ActionRunner(target="dev", profile=None, executor=broken, python="python")
    status = actions.wait(actions.start("check_report", {"through": "2025-12-04"}))
    assert status["state"] == "failed"
    assert "databricks not found" in status["output"]


def test_only_one_action_runs_at_a_time():
    executor = FakeExecutor(block=True)
    actions = runner(executor)
    first = actions.start("check_report", {"through": "2025-12-04"})
    assert actions.status(first)["state"] == "running"
    with pytest.raises(ActionBusy):
        actions.start("check_report", {"through": "2025-12-06"})
    executor.release.set()
    actions.wait(first)
    second = actions.start("check_report", {"through": "2025-12-06"})
    assert actions.wait(second)["state"] == "succeeded"


def test_unknown_run_id_raises_key_error():
    with pytest.raises(KeyError):
        runner(FakeExecutor()).status("missing")


def test_long_output_keeps_the_tail():
    actions = runner(FakeExecutor(output="x" * 30_000 + "END"))
    status = actions.wait(actions.start("check_report", {"through": "2025-12-04"}))
    assert status["output"].endswith("END")
    assert len(status["output"]) <= 20_000
