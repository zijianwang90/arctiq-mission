"""Builds the platform and the legacy baseline structure for one bundle target.

    uv run python scripts/rebuild.py --profile arctiq-free            # dev target
    uv run python scripts/rebuild.py --profile arctiq-free --clean    # drop first

Every step is idempotent, so a repeat run converges on the same objects:

1. create catalogs, schemas, volumes, and legacy tables with SQL;
   with --grants, reconcile ownership and grants (src/platform/grants.yaml)
   before deploying, because a pipeline that runs as a domain deployer can
   only be deployed once that deployer may use its catalog;
2. deploy the bundle;
3. run the deliver_sources job, which regenerates the data inside Databricks,
   checks the committed checksums, and delivers the reference files;
4. load the legacy reference tables and month-end report view.

Daily files are delivered by advance_clock.py. Ownership and grants are applied
by the grant reconciler (step 7).
"""

from __future__ import annotations

import argparse
import time

from reconcile_grants import reconcile
from workspace import LEGACY_DIR, ROOT, Workspace, add_common_arguments, write_evidence

PLATFORM = ROOT / "src" / "platform"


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
    parser.add_argument("--grants", action="store_true",
                        help="reconcile grants.yaml before deploying (ci only: it hands the "
                             "schemas to the domain deployers)")
    args = parser.parse_args()
    if args.grants and args.target != "ci":
        parser.error("--grants applies only to the ci target")

    started = time.monotonic()
    ws = Workspace.connect(args)
    print(f"Target {ws.target}, catalog prefix '{ws.prefix}', warehouse {ws.warehouse_id}")
    if args.clean:
        print("Dropping existing catalogs")
        ws.sql_file(PLATFORM / "teardown.sql")
        ws.sql_file(LEGACY_DIR / "teardown.sql")

    print("Creating catalogs, schemas, volumes, and legacy tables")
    ws.sql_file(PLATFORM / "setup.sql")
    ws.sql_file(LEGACY_DIR / "setup.sql")
    if args.grants:
        print("Reconciling ownership and grants")
        reconcile(ws)
    print("Deploying the bundle")
    ws.deploy()
    print("Delivering reference files from the deliver_sources job")
    delivery = ws.run_job("deliver_sources", {"system": "all"})
    print(f"  generator checksums match on Python {delivery['generator']['python']}")
    print("Loading legacy reference tables and the month-end report view")
    ws.sql_file(LEGACY_DIR / "reference.sql")

    objects = inventory(ws)
    for catalog, items in objects.items():
        print(f"{catalog}: {len(items)} objects")
    seconds = round(time.monotonic() - started)
    print(f"Finished in {seconds} seconds")
    path = write_evidence("rebuild", ws, {"clean": args.clean, "seconds": seconds,
                                          "delivery": delivery, "objects": objects})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
