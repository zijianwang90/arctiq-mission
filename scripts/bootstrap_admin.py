"""The one-time administrator step that lets automation build the platform.

    uv run python scripts/bootstrap_admin.py --profile arctiq-free \\
        --platform-principal <application id>

Run once by a workspace administrator. Idempotent. It grants the platform
service principal (the GitHub Actions deployer) exactly three privileges:

* the databricks-sql-access entitlement, without which the SQL APIs refuse it;
* CREATE CATALOG on the metastore, so it creates and therefore owns the
  platform's catalogs;
* CAN_USE on the SQL warehouse, so its scripts can run SQL statements.

Everything else, from catalogs to pipelines, is built by that principal from
the repository. Creating the principal and its OAuth secret is a separate
administrator task recorded in docs/architecture.md.
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

from workspace import ROOT, Workspace, add_common_arguments, write_evidence

APPLICATION_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def _checked(application_id: str) -> str:
    if not APPLICATION_ID.fullmatch(application_id):
        raise ValueError(f"Not a service principal application id: {application_id!r}")
    return application_id


def grant_statements(application_id: str) -> list[str]:
    return [f"GRANT CREATE CATALOG ON METASTORE TO `{_checked(application_id)}`"]


def warehouse_acl(application_id: str) -> dict[str, Any]:
    return {"access_control_list": [{"service_principal_name": _checked(application_id),
                                     "permission_level": "CAN_USE"}]}


def entitlement_patch() -> dict[str, Any]:
    return {"schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
            "Operations": [{"op": "add", "path": "entitlements",
                            "value": [{"value": "databricks-sql-access"}]}]}


def principal_id(ws: Workspace, application_id: str) -> str:
    for principal in ws.cli_json(["service-principals", "list"]):
        if principal.get("applicationId") == _checked(application_id):
            return principal["id"]
    raise SystemExit(f"No service principal with application id {application_id}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--platform-principal", required=True,
                        help="application id of the platform service principal")
    args = parser.parse_args()

    ws = Workspace.connect(args)
    ws.cli(["service-principals", "patch", principal_id(ws, args.platform_principal),
            "--json", json.dumps(entitlement_patch())])
    print("Granted the databricks-sql-access entitlement")
    for statement in grant_statements(args.platform_principal):
        ws.sql(statement)
        print(f"Ran: {statement}")
    ws.cli_json(["permissions", "update", "warehouses", ws.warehouse_id, "--json",
                 json.dumps(warehouse_acl(args.platform_principal))])
    print(f"Granted CAN_USE on warehouse {ws.warehouse_id}")
    metastore = [row[:2] for row in ws.sql("SHOW GRANTS ON METASTORE")
                 if row[0] == args.platform_principal]
    path = write_evidence("bootstrap-admin", ws, {"platform_principal": args.platform_principal,
                                                  "metastore_grants": metastore,
                                                  "warehouse_id": ws.warehouse_id})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
