"""Delivers the daily source files up to a business date.

    uv run python scripts/advance_clock.py --profile arctiq-free --through 2025-11-30
    uv run python scripts/advance_clock.py --profile arctiq-free --through 2025-12-10 \\
        --system legacy --legacy-loader v2

Runs the deliver_sources job, which regenerates the data inside Databricks and
copies the files that are missing from each landing volume. Shipment events
arrive by arrival date and order lines by order date, as each domain would
send them. The clock only moves forward, and a repeat run changes nothing.

For the legacy system, the job also runs the teams' loaders. Loader v2 is
Distribution's release that writes freight_cost_usd instead of freight_cost.
COPY INTO skips files it has already loaded, so earlier days keep the loader
version they were loaded with. The new platform's pipelines run separately.
"""

from __future__ import annotations

import argparse
import time
from datetime import date

from workspace import ROOT, Workspace, add_common_arguments, write_evidence


def evidence_name(system: str, through: date) -> str:
    return f"clock-{system}-{through.isoformat()}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--through", type=date.fromisoformat, required=True,
                        help="last business date to deliver (YYYY-MM-DD)")
    parser.add_argument("--system", choices=("platform", "legacy", "all"), default="all")
    parser.add_argument("--legacy-loader", choices=("v1", "v2"), default="v1",
                        help="Distribution's legacy loader release for newly loaded days")
    args = parser.parse_args()

    started = time.monotonic()
    ws = Workspace.connect(args)
    result = ws.run_job("deliver_sources", {"through": args.through.isoformat(),
                                            "system": args.system,
                                            "legacy_loader": args.legacy_loader})
    for system, counts in result["delivered"].items():
        print(f"{system}: delivered " + ", ".join(f"{n} new {s} files" for s, n in counts.items()))
    for table, counts in result["legacy_loaded"].items():
        print(f"legacy {table}: {counts.get('num_inserted_rows', 0)} rows loaded")
    seconds = round(time.monotonic() - started)
    print(f"Finished in {seconds} seconds ({result['seconds']} inside the job): {result['run_url']}")
    path = write_evidence(evidence_name(args.system, args.through), ws,
                          {"seconds": seconds, **result})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
