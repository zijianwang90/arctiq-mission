"""Makes catalog and schema ownership and privileges match src/platform/grants.yaml.

    uv run python scripts/reconcile_grants.py --target ci            # apply
    uv run python scripts/reconcile_grants.py --target ci --check    # report only

Runs as the platform principal, which owns the catalogs. For each catalog and
schema in the file it sets the owner, grants missing privileges, and revokes
privileges granted directly on the object that the file does not list. A run
that finds nothing to change shows the permissions are exactly as declared.
``--check`` exits with status 1 if anything differs, without changing it.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml

from workspace import ROOT, Workspace, add_common_arguments, write_evidence

GRANTS = ROOT / "src" / "platform" / "grants.yaml"
SAFE_PRINCIPAL = re.compile(r"[A-Za-z0-9_.@ -]+")


def load_grants(path: Path = GRANTS) -> dict[str, Any]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def quote(principal: str) -> str:
    if not SAFE_PRINCIPAL.fullmatch(principal):
        raise ValueError(f"Unexpected principal name {principal!r}")
    return f"`{principal}`"


def normalise(privilege: str) -> str:
    return privilege.replace("_", " ").upper().strip()


def _privileges(grants: dict[str, list[str]], ids: dict[str, str]) -> dict[str, set[str]]:
    return {ids[name]: {normalise(p) for p in privileges} for name, privileges in grants.items()}


def desired_state(spec: dict[str, Any], ids: dict[str, str], prefix: str
                  ) -> dict[str, dict[str, Any]]:
    """Owner and privileges per catalog and schema, with principals resolved."""
    state: dict[str, dict[str, Any]] = {}
    for catalog, config in spec["catalogs"].items():
        name = prefix + catalog
        state[name] = {"type": "CATALOG", "owner": ids[config["owner"]],
                       "privileges": _privileges(config.get("grants", {}), ids)}
        for schema, schema_config in config.get("schemas", {}).items():
            state[f"{name}.{schema}"] = {
                "type": "SCHEMA", "owner": ids[schema_config["owner"]],
                "privileges": _privileges(schema_config.get("grants", {}), ids)}
    return state


def actual_privileges(rows: list[list[Any]], name: str) -> dict[str, set[str]]:
    """Privileges from SHOW GRANTS that were granted on ``name`` itself, not inherited."""
    found: dict[str, set[str]] = {}
    for principal, action, _object_type, object_key in (row[:4] for row in rows):
        if str(object_key).replace("`", "") == name:
            found.setdefault(principal, set()).add(normalise(action))
    return found


def plan(name: str, desired: dict[str, Any], owner: str, actual: dict[str, set[str]]
         ) -> list[str]:
    kind = desired["type"]
    statements = []
    if owner != desired["owner"]:
        statements.append(f"ALTER {kind} {name} OWNER TO {quote(desired['owner'])}")
    wanted = desired["privileges"]
    for principal in sorted(wanted.keys() | actual.keys()):
        have, want = actual.get(principal, set()), wanted.get(principal, set())
        statements += [f"GRANT {p} ON {kind} {name} TO {quote(principal)}"
                       for p in sorted(want - have)]
        statements += [f"REVOKE {p} ON {kind} {name} FROM {quote(principal)}"
                       for p in sorted(have - want)]
    return statements


def resolve(ws: Workspace, spec: dict[str, Any]) -> dict[str, str]:
    by_name = {p.get("displayName"): p.get("applicationId")
               for p in ws.cli_json(["service-principals", "list"])}
    groups = {g.get("displayName") for g in ws.cli_json(["groups", "list"])}
    ids = {}
    for key, principal in spec["principals"].items():
        if "service_principal" in principal:
            if principal["service_principal"] not in by_name:
                sys.exit(f"Service principal {principal['service_principal']} does not exist; "
                         "run scripts/bootstrap_admin.py as an administrator.")
            ids[key] = by_name[principal["service_principal"]]
        else:
            if principal["group"] not in groups:
                sys.exit(f"Group {principal['group']} does not exist; "
                         "run scripts/bootstrap_admin.py as an administrator.")
            ids[key] = principal["group"]
    return ids


def current_owner(ws: Workspace, name: str, kind: str) -> str:
    if kind == "CATALOG":
        rows = ws.sql("SELECT catalog_owner FROM system.information_schema.catalogs "
                      f"WHERE catalog_name = '{name}'")
    else:
        catalog, schema = name.split(".")
        rows = ws.sql(f"SELECT schema_owner FROM {catalog}.information_schema.schemata "
                      f"WHERE schema_name = '{schema}'")
    if not rows:
        sys.exit(f"{kind.lower()} {name} does not exist; run scripts/rebuild.py first.")
    return rows[0][0]


def reconcile(ws: Workspace, *, check: bool = False) -> dict[str, list[str]]:
    """Applies grants.yaml, or with ``check`` only reports; returns the statements per object."""
    spec = load_grants()
    desired = desired_state(spec, resolve(ws, spec), ws.prefix)
    changes: dict[str, list[str]] = {}
    for name, wanted in desired.items():
        owner = current_owner(ws, name, wanted["type"])
        actual = actual_privileges(ws.sql(f"SHOW GRANTS ON {wanted['type']} {name}"), name)
        statements = plan(name, wanted, owner, actual)
        if statements:
            changes[name] = statements
        for statement in statements:
            print(("Would run: " if check else "Ran: ") + statement)
            if not check:
                ws.sql(statement)
    count = sum(len(s) for s in changes.values())
    print(f"{len(desired)} catalogs and schemas, {count} changes"
          + (" needed" if check else " made"))
    path = write_evidence("grants-check" if check else "grants", ws,
                          {"objects": len(desired), "changes": changes, "check": check})
    print(f"Evidence: {path.relative_to(ROOT)}")
    return changes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--check", action="store_true", help="report differences only")
    args = parser.parse_args()
    changes = reconcile(Workspace.connect(args), check=args.check)
    if args.check and changes:
        sys.exit(1)


if __name__ == "__main__":
    main()
