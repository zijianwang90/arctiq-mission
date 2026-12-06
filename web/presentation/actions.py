"""Runs whitelisted demo scripts on behalf of the page.

The browser never sends a command, only an action name and parameters. Each
action maps to one script in ``scripts/``; every parameter is checked against
an allowed pattern or set before a command is built. Commands run as an
argument list without a shell, one at a time, because the Databricks job they
start allows a single concurrent run.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_LIMIT = 20_000

Executor = Callable[[list[str]], tuple[int, str]]


class ActionError(ValueError):
    """The action or its parameters are not allowed."""


class ActionBusy(RuntimeError):
    """Another action is still running."""


def _date(value: str) -> str:
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ActionError(f"Not a date: {value!r}")
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise ActionError(f"Not a date: {value!r}") from error
    return value


def _choice(*allowed: str) -> Callable[[str], str]:
    def check(value: str) -> str:
        if value not in allowed:
            raise ActionError(f"{value!r} is not one of {allowed}")
        return value
    return check


@dataclass(frozen=True)
class Parameter:
    name: str
    flag: str
    check: Callable[[str], str]
    default: str | None = None  # None means required


@dataclass(frozen=True)
class Action:
    script: str
    fixed: tuple[str, ...]
    parameters: tuple[Parameter, ...]


ACTIONS = {
    "advance_clock": Action("advance_clock.py", (), (
        Parameter("through", "--through", _date),
        Parameter("system", "--system", _choice("legacy", "platform", "all"), "legacy"),
        Parameter("legacy_loader", "--legacy-loader", _choice("v1", "v2"), "v1"),
    )),
    "check_report": Action("check_report.py", ("--system", "legacy"), (
        Parameter("through", "--through", _date),
    )),
}


def build_command(name: str, params: dict[str, Any], *, target: str, profile: str | None,
                  python: str) -> list[str]:
    action = ACTIONS.get(name)
    if action is None:
        raise ActionError(f"Unknown action {name!r}")
    unknown = set(params) - {p.name for p in action.parameters}
    if unknown:
        raise ActionError(f"Unknown parameters {sorted(unknown)}")
    command = [python, str(ROOT / "scripts" / action.script), *action.fixed]
    for parameter in action.parameters:
        value = params.get(parameter.name, parameter.default)
        if value is None:
            raise ActionError(f"Missing parameter {parameter.name!r}")
        command += [parameter.flag, parameter.check(str(value))]
    command += ["--target", target] + (["--profile", profile] if profile else [])
    return command


# Commands the presenter runs in a visible terminal during the demo, by name.
# They use the presenter's own CLI profiles, so they are fixed here rather
# than built from the server's target and profile.
TERMINAL_COMMANDS = {
    "check_permissions": ("uv", "run", "python", "scripts/check_permissions.py",
                          "--target", "ci", "--profile", "arctiq-finance"),
}


def terminal_command(name: str) -> list[str]:
    """The macOS command that opens a Ghostty window running a named command.

    A login shell puts uv on the PATH; after the command the window stays open
    on a shell, so the output can be shown and the command run again.
    """
    if name not in TERMINAL_COMMANDS:
        raise ActionError(f"Unknown terminal command {name!r}")
    script = f"{shlex.join(TERMINAL_COMMANDS[name])}; exec /bin/zsh -l"
    return ["open", "-na", "Ghostty", "--args", f"--working-directory={ROOT}",
            "-e", "/bin/zsh", "-lc", script]


def open_terminal(command: list[str]) -> None:
    subprocess.run(command, check=True, capture_output=True, timeout=15)


def run_subprocess(command: list[str]) -> tuple[int, str]:
    result = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
    return result.returncode, result.stdout + result.stderr


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ActionRunner:
    def __init__(self, *, target: str, profile: str | None, python: str,
                 executor: Executor = run_subprocess) -> None:
        self.target, self.profile, self.python = target, profile, python
        self._executor = executor
        self._runs: dict[str, dict[str, Any]] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._lock = threading.Lock()

    def start(self, name: str, params: dict[str, Any]) -> str:
        command = build_command(name, params, target=self.target, profile=self.profile,
                                python=self.python)
        with self._lock:
            if any(run["state"] == "running" for run in self._runs.values()):
                raise ActionBusy("Another action is still running")
            run_id = uuid.uuid4().hex[:12]
            self._runs[run_id] = {"id": run_id, "action": name, "params": params,
                                  "state": "running", "output": "", "started_at": _now(),
                                  "finished_at": None}
        thread = threading.Thread(target=self._run, args=(run_id, command), daemon=True)
        self._threads[run_id] = thread
        thread.start()
        return run_id

    def _run(self, run_id: str, command: list[str]) -> None:
        try:
            returncode, output = self._executor(command)
        except Exception as error:  # noqa: BLE001 - report any failure to the page
            returncode, output = 1, f"{type(error).__name__}: {error}"
        with self._lock:
            self._runs[run_id].update(state="succeeded" if returncode == 0 else "failed",
                                      output=output[-OUTPUT_LIMIT:], finished_at=_now())

    def status(self, run_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(self._runs[run_id])

    def wait(self, run_id: str, timeout: float = 10) -> dict[str, Any]:
        self._threads[run_id].join(timeout)
        return self.status(run_id)
