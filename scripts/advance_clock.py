"""Delivers the daily source files up to a business date.

    uv run python scripts/advance_clock.py --profile arctiq-free --through 2025-11-30
    uv run python scripts/advance_clock.py --profile arctiq-free --through 2025-12-10 \\
        --system legacy --legacy-loader v2

Shipment events are delivered by arrival date and order lines by order date,
as each domain would send them. Only files missing from the volume are
uploaded, so the clock only moves forward and a repeat run changes nothing.

For the legacy system, the script also runs the teams' loaders. Loader v2 is
Distribution's release that writes freight_cost_usd instead of freight_cost.
COPY INTO skips files it has already loaded, so earlier days keep the loader
version they were loaded with. The new platform's pipelines run separately.
"""

from __future__ import annotations

import argparse
from datetime import date

from workspace import GENERATED, LEGACY_DIR, ROOT, Workspace, add_common_arguments, write_evidence

SOURCES = {
    # name: (generated directory, extension)
    "shipments": (GENERATED / "raw/distribution/shipments", ".jsonl"),
    "order_lines": (GENERATED / "raw/finance/order_lines", ".csv"),
}
PLATFORM_VOLUMES = {
    "shipments": "/Volumes/{prefix}kestrel_distribution/raw/landing/shipments",
    "order_lines": "/Volumes/{prefix}kestrel_finance/raw/landing/order_lines",
}
LEGACY_VOLUME = "/Volumes/{prefix}kestrel_legacy/shared_db/landing/{source}"
FREIGHT_COLUMN = {"v1": "freight_cost", "v2": "freight_cost_usd"}


def files_through(source: str, through: date) -> list[str]:
    directory, extension = SOURCES[source]
    return sorted(path.name for path in directory.glob(f"*{extension}")
                  if date.fromisoformat(path.stem) <= through)


def deliver(ws: Workspace, volume_dir: str, source: str, names: list[str]) -> int:
    directory, _ = SOURCES[source]
    return len(ws.upload_missing(directory, ws.render(volume_dir), names))


def run_legacy_loaders(ws: Workspace, files: dict[str, list[str]], loader: str) -> None:
    def file_list(names: list[str]) -> str:
        return ", ".join(f"'{name}'" for name in names)

    template = (LEGACY_DIR / "load_order_lines.sql").read_text(encoding="utf-8")
    ws.sql(template.replace("{files}", file_list(files["order_lines"])))
    template = (LEGACY_DIR / "load_shipments.sql").read_text(encoding="utf-8")
    ws.sql(template.replace("{files}", file_list(files["shipments"]))
           .replace("{freight_column}", FREIGHT_COLUMN[loader]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--through", type=date.fromisoformat, required=True,
                        help="last business date to deliver (YYYY-MM-DD)")
    parser.add_argument("--system", choices=("platform", "legacy", "all"), default="all")
    parser.add_argument("--legacy-loader", choices=tuple(FREIGHT_COLUMN), default="v1",
                        help="Distribution's legacy loader release for newly loaded days")
    args = parser.parse_args()

    ws = Workspace.connect(args)
    files = {source: files_through(source, args.through) for source in SOURCES}
    delivered: dict[str, dict[str, int]] = {}

    if args.system in ("platform", "all"):
        delivered["platform"] = {source: deliver(ws, PLATFORM_VOLUMES[source], source, names)
                                 for source, names in files.items()}
    if args.system in ("legacy", "all"):
        delivered["legacy"] = {
            source: deliver(ws, LEGACY_VOLUME.replace("{source}", source), source, names)
            for source, names in files.items()}
        run_legacy_loaders(ws, files, args.legacy_loader)

    for system, counts in delivered.items():
        print(f"{system}: delivered " + ", ".join(f"{n} new {s} files" for s, n in counts.items()))
    path = write_evidence(f"clock-{args.through.isoformat()}", ws, {
        "through": args.through.isoformat(),
        "system": args.system,
        "legacy_loader": args.legacy_loader if args.system != "platform" else None,
        "files_through_date": {source: len(names) for source, names in files.items()},
        "delivered": delivered,
    })
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
