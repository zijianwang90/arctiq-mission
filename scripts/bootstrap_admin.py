"""The one-time administrator step that lets automation build the platform.

    uv run python scripts/bootstrap_admin.py --profile arctiq-free \\
        --platform-principal <application id> [--finance-user <user name>]

Run once by a workspace administrator. Idempotent. It grants the platform
service principal (the GitHub Actions deployer) exactly three privileges:

* the databricks-sql-access entitlement, without which the SQL APIs refuse it;
* CREATE CATALOG on the metastore, so it creates and therefore owns the
  platform's catalogs;
* CAN_USE on the SQL warehouse, so its scripts can run SQL statements.

It also creates the identities that only an administrator can create:

* the domain deployers kestrel-distribution-deployer and
  kestrel-finance-deployer, service principals with no secret, which own each
  domain's schemas and run its pipeline;
* the Service Principal User role for the platform principal on each, so it
  can deploy pipelines that run as them;
* the groups distribution_engineers, finance_engineers, and finance_analysts,
  and, with --finance-user, that user's membership of finance_analysts. The
  user name is an argument so it never enters the repository.

Everything else, from catalogs to grants, is built by the platform principal
from the repository (src/platform/grants.yaml). Creating the platform
principal and its OAuth secret is a separate administrator task recorded in
docs/architecture.md.
"""

from __future__ import annotations

import argparse
import json
import re
from typing import Any

from workspace import ROOT, Workspace, add_common_arguments, write_evidence

DOMAIN_PRINCIPALS = ("kestrel-distribution-deployer", "kestrel-finance-deployer")
GROUPS = ("distribution_engineers", "finance_engineers", "finance_analysts")
PATCH = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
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


def service_principal_body(name: str) -> dict[str, Any]:
    return {"displayName": name, "active": True,
            "entitlements": [{"value": "workspace-access"}, {"value": "databricks-sql-access"}]}


def add_member_patch(member_id: str) -> dict[str, Any]:
    return {"schemas": [PATCH],
            "Operations": [{"op": "add", "path": "members", "value": [{"value": member_id}]}]}


def service_principal_user_rules(rules: list[dict[str, Any]], application_id: str
                                 ) -> list[dict[str, Any]]:
    """The rule set with the platform principal added as a Service Principal User."""
    principal = f"servicePrincipals/{_checked(application_id)}"
    updated = [dict(rule, principals=list(rule["principals"])) for rule in rules]
    for rule in updated:
        if rule["role"] == "roles/servicePrincipal.user":
            if principal not in rule["principals"]:
                rule["principals"].append(principal)
            return updated
    return updated + [{"role": "roles/servicePrincipal.user", "principals": [principal]}]


def ensure_service_principal(ws: Workspace, name: str) -> dict[str, Any]:
    for principal in ws.cli_json(["service-principals", "list"]):
        if principal.get("displayName") == name:
            ws.cli(["service-principals", "patch", principal["id"], "--json",
                    json.dumps({"schemas": [PATCH], "Operations": [
                        {"op": "add", "path": "entitlements",
                         "value": service_principal_body(name)["entitlements"]}]})])
            return principal
    return ws.cli_json(["service-principals", "create", "--json",
                        json.dumps(service_principal_body(name))])


def ensure_group(ws: Workspace, name: str) -> dict[str, Any]:
    for group in ws.cli_json(["groups", "list"]):
        if group.get("displayName") == name:
            return group
    return ws.cli_json(["groups", "create", "--json", json.dumps({"displayName": name})])


def account_id(ws: Workspace) -> str:
    details = ws.cli_json(["auth", "describe"]).get("details", {})
    value = details.get("configuration", {}).get("account_id", {}).get("value")
    if not value:
        raise SystemExit("No account_id in the CLI configuration; pass --account-id.")
    return value


def grant_service_principal_user(ws: Workspace, account: str, domain_app_id: str,
                                 platform_app_id: str) -> None:
    name = f"accounts/{account}/servicePrincipals/{domain_app_id}/ruleSets/default"
    path = "/api/2.0/preview/accounts/access-control/rule-sets"
    current = ws.cli_json(["api", "get", f"{path}?name={name}&etag="])
    rules = service_principal_user_rules(current.get("grant_rules", []), platform_app_id)
    ws.cli_json(["api", "put", path, "--json", json.dumps(
        {"name": name, "rule_set": {"name": name, "etag": current["etag"],
                                    "grant_rules": rules}})])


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
    parser.add_argument("--finance-user", help="user name to add to finance_analysts")
    parser.add_argument("--account-id", help="account id; read from the CLI profile if omitted")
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
    account = args.account_id or account_id(ws)
    domain = {}
    for name in DOMAIN_PRINCIPALS:
        principal = ensure_service_principal(ws, name)
        grant_service_principal_user(ws, account, principal["applicationId"],
                                     args.platform_principal)
        domain[name] = principal["applicationId"]
        print(f"Service principal {name} ({principal['applicationId']}); "
              "the platform principal may deploy as it")
    groups = {name: ensure_group(ws, name)["id"] for name in GROUPS}
    print(f"Groups: {', '.join(groups)}")
    if args.finance_user:
        users = ws.cli_json(["users", "list", "--filter", f'userName eq "{args.finance_user}"'])
        if not users:
            raise SystemExit(f"No user {args.finance_user}")
        group = ws.cli_json(["groups", "get", groups["finance_analysts"]])
        if users[0]["id"] not in {m["value"] for m in group.get("members", [])}:
            ws.cli(["groups", "patch", groups["finance_analysts"], "--json",
                    json.dumps(add_member_patch(users[0]["id"]))])
        print("Finance test user is a member of finance_analysts")
    metastore = [row[:2] for row in ws.sql("SHOW GRANTS ON METASTORE")
                 if row[0] == args.platform_principal]
    path = write_evidence("bootstrap-admin", ws, {"platform_principal": args.platform_principal,
                                                  "metastore_grants": metastore,
                                                  "warehouse_id": ws.warehouse_id,
                                                  "domain_principals": domain,
                                                  "groups": list(groups),
                                                  "finance_user_added": bool(args.finance_user)})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
