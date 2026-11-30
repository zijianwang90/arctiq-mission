"""Runs the workspace contract gate for a pull request.

    uv run python scripts/run_gate.py --target gate

Deploys the pull request's bundle to the ``gate`` target and runs its
``distribution_refresh`` job. In that target the Distribution pipeline rebuilds
from the ci landing files into ``silver_candidate``, the gate task builds the
candidate ``shipments_v1`` in ``shared_candidate`` and checks it against the
contract and Finance's month-end query over the published version. Nothing
published is written. The script fails if the gate fails.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time

from workspace import ROOT, Workspace, add_common_arguments, write_evidence

PLATFORM = ROOT / "src" / "platform"
GATE_OUTPUT = re.compile(r"^Task contract_gate:\s*\n(\{.*\})\s*$", re.MULTILINE)
GATE_FAILURE = re.compile(r"Contract gate failed.*", re.DOTALL)


def gate_result(output: str) -> dict | None:
    """The gate task's JSON from ``bundle run`` output, if it reported one."""
    match = GATE_OUTPUT.search(output)
    return json.loads(match.group(1)) if match else None


def failure_message(error: str) -> str:
    match = GATE_FAILURE.search(error)
    return match.group(0).strip() if match else error.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.set_defaults(target="gate")
    args = parser.parse_args()
    if args.target != "gate":
        sys.exit("The pull request gate only runs against the gate target.")

    started = time.monotonic()
    ws = Workspace.connect(args)
    print("Ensuring the candidate schemas exist")
    ws.sql_file(PLATFORM / "setup.sql")
    print("Deploying the pull request to the gate target")
    ws.deploy()
    print("Running the pipeline and the contract gate into the candidate schemas")
    try:
        output = ws.cli(["bundle", "run", "--target", ws.target, "distribution_refresh"])
    except RuntimeError as error:
        message = failure_message(str(error))
        write_evidence("contract-gate", ws, {"passed": False, "error": message,
                                             "seconds": round(time.monotonic() - started)})
        sys.exit(f"The workspace contract gate failed:\n{message}")
    result = gate_result(output) or {}
    result["seconds"] = round(time.monotonic() - started)
    path = write_evidence("contract-gate", ws, result)
    print(json.dumps(result, indent=2))
    print(f"Evidence: {path.relative_to(ROOT)}")
    if not result.get("passed"):
        sys.exit("The workspace contract gate did not report a pass.")


if __name__ == "__main__":
    main()
