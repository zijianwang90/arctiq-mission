"""Builds the platform and the legacy baseline structure for one bundle target.

    uv run python scripts/rebuild.py --profile arctiq-free            # dev target
    uv run python scripts/rebuild.py --profile arctiq-free --clean    # drop first

Every step is idempotent, so a repeat run converges on the same objects. The
run creates catalogs, schemas, and volumes, uploads reference files, and loads
the legacy reference tables. Daily files are delivered by advance_clock.py.
Ownership and grants are applied by the grant reconciler (step 7).
"""

from __future__ import annotations

import argparse
import json
import sys

from workspace import GENERATED, LEGACY_DIR, ROOT, Workspace, add_common_arguments, write_evidence

PLATFORM = ROOT / "src" / "platform"
LEGACY = LEGACY_DIR
EXPECTED_CHECKSUMS = ROOT / "src" / "generator" / "expected_checksums.json"

REFERENCE_FILES = {
    # volume directory: generated files
    "/Volumes/{prefix}kestrel_distribution/raw/landing/reference": [
        "raw/distribution/warehouses.csv"],
    "/Volumes/{prefix}kestrel_finance/raw/landing/reference": [
        "raw/finance/customers.csv", "raw/finance/products.csv"],
}
LEGACY_REFERENCE = "/Volumes/{prefix}kestrel_legacy/shared_db/landing/reference"


def check_generated_data() -> dict[str, str]:
    """Refuses to upload data that differs from the committed generator output."""
    manifest_path = GENERATED / "manifest.json"
    if not manifest_path.exists():
        sys.exit("No generated data. Run: uv run kestrel-generate")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = json.loads(EXPECTED_CHECKSUMS.read_text(encoding="utf-8"))
    if manifest["checksums"] != expected:
        sys.exit("data/generated does not match expected_checksums.json. "
                 "Run: uv run kestrel-generate")
    return {"seed": manifest["seed"], "generator_version": manifest["generator_version"]}


def build_platform(ws: Workspace) -> None:
    print("Platform: catalogs, schemas, volumes")
    ws.sql_file(PLATFORM / "setup.sql")
    for volume_dir, files in REFERENCE_FILES.items():
        for relative in files:
            source = GENERATED / relative
            ws.upload(source, f"{ws.render(volume_dir)}/{source.name}")
    print("Platform: reference files uploaded")


def build_legacy(ws: Workspace) -> None:
    print("Legacy: shared schema and tables")
    ws.sql_file(LEGACY / "setup.sql")
    for relative in ("raw/distribution/warehouses.csv", "raw/finance/customers.csv",
                     "raw/finance/products.csv"):
        source = GENERATED / relative
        ws.upload(source, f"{ws.render(LEGACY_REFERENCE)}/{source.name}")
    ws.sql_file(LEGACY / "reference.sql")
    print("Legacy: reference tables and month-end report view")


def inventory(ws: Workspace) -> dict[str, list[str]]:
    objects: dict[str, list[str]] = {}
    for catalog in ("kestrel_distribution", "kestrel_finance", "kestrel_legacy"):
        name = f"{ws.prefix}{catalog}"
        schemas = ws.sql(f"SELECT schema_name FROM {name}.information_schema.schemata "
                         "WHERE schema_name <> 'information_schema' ORDER BY 1")
        volumes = ws.sql(f"SELECT volume_schema || '.' || volume_name "
                         f"FROM {name}.information_schema.volumes ORDER BY 1")
        tables = ws.sql(f"SELECT table_schema || '.' || table_name || ' (' || table_type || ')' "
                        f"FROM {name}.information_schema.tables "
                        "WHERE table_schema <> 'information_schema' ORDER BY 1")
        objects[name] = ([f"schema {r[0]}" for r in schemas] + [f"volume {r[0]}" for r in volumes]
                         + [f"table {r[0]}" for r in tables])
    return objects


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--clean", action="store_true",
                        help="drop this target's catalogs before building")
    args = parser.parse_args()

    data = check_generated_data()
    ws = Workspace.connect(args)
    print(f"Target {ws.target}, catalog prefix '{ws.prefix}', warehouse {ws.warehouse_id}")
    if args.clean:
        print("Dropping existing catalogs")
        ws.sql_file(PLATFORM / "teardown.sql")
        ws.sql_file(LEGACY / "teardown.sql")
    build_platform(ws)
    build_legacy(ws)

    objects = inventory(ws)
    for catalog, items in objects.items():
        print(f"{catalog}: {len(items)} objects")
    path = write_evidence("rebuild", ws, {"clean": args.clean, "data": data, "objects": objects})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
