"""Records the legacy and platform timelines that the presentation replays.

    uv run python scripts/record_legacy_timeline.py --profile arctiq-free

Rebuilds the target from scratch, delivers January to November with loader v1
to both systems and checks the November close on each, then moves the legacy
system through December with Distribution's loader v2 and checks the report at
each stop. Finally it moves the new platform to the discovery date and the
December close, refreshing both domains and checking the report at each. Every
step writes evidence to ``evidence/<target>/``; the page reads those files.
Takes about 25 minutes, almost all of it Databricks job and warehouse time.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from workspace import EVIDENCE, ROOT, add_common_arguments

BASELINE = date(2025, 11, 30)
# Distribution deploys loader v2 on December 1; a carrier invoice
# reconciliation exposes the gap on December 10.
INCIDENT_STOPS = (date(2025, 12, 2), date(2025, 12, 4), date(2025, 12, 6), date(2025, 12, 8),
                  date(2025, 12, 10))
# The new platform is checked at the same November close, on the day the legacy
# gap was discovered, and at the December close.
PLATFORM_STOPS = (BASELINE, date(2025, 12, 10), date(2025, 12, 31))


def _platform_stop(stop: date, *, deliver: bool) -> list[list[str]]:
    steps = [["advance_clock.py", "--through", stop.isoformat(), "--system", "platform"]] \
        if deliver else []
    return steps + [
        ["databricks", "bundle", "run", "distribution_refresh"],
        ["databricks", "bundle", "run", "finance_refresh"],
        ["check_report.py", "--system", "platform", "--through", stop.isoformat()],
    ]


def rehearsal_plan(target: str, profile: str | None) -> list[list[str]]:
    """Each step is a script name followed by its arguments."""
    common = ["--target", target] + (["--profile", profile] if profile else [])
    plan = [
        ["rebuild.py", "--clean"],
        ["advance_clock.py", "--through", BASELINE.isoformat(), "--system", "all",
         "--legacy-loader", "v1"],
        ["check_report.py", "--system", "legacy", "--through", BASELINE.isoformat()],
        *_platform_stop(BASELINE, deliver=False),
    ]
    for stop in INCIDENT_STOPS:
        plan.append(["advance_clock.py", "--through", stop.isoformat(), "--system", "legacy",
                     "--legacy-loader", "v2"])
        plan.append(["check_report.py", "--system", "legacy", "--through", stop.isoformat()])
    for stop in PLATFORM_STOPS[1:]:
        plan += _platform_stop(stop, deliver=True)
    return [step + common for step in plan]


def command(step: list[str], *, python: str, root: Path) -> list[str]:
    """A plan step as a command line: scripts run with Python, CLI steps as they are."""
    script, *arguments = step
    if script.endswith(".py"):
        return [python, str(root / "scripts" / script), *arguments]
    return step


def stale_evidence(folder: Path) -> list[Path]:
    """Timeline records from earlier runs, which would mix into the new timeline."""
    if not folder.is_dir():
        return []
    return [path for pattern in ("clock-*.json", "report-*.json")
            for path in folder.glob(pattern)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    args = parser.parse_args()

    for path in stale_evidence(EVIDENCE / args.target):
        path.unlink()
    started = time.monotonic()
    for number, step in enumerate(rehearsal_plan(args.target, args.profile), 1):
        print(f"[{number}] {' '.join(step)}", flush=True)
        result = subprocess.run(command(step, python=sys.executable, root=ROOT), cwd=ROOT)
        if result.returncode != 0:
            sys.exit(f"Step {number} failed; the timeline is incomplete.")
    print(f"Recorded the timelines in {round(time.monotonic() - started)} seconds")


if __name__ == "__main__":
    main()
