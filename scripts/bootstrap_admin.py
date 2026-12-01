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
* the groups distribution_engineers, finance_engineers, and finance_analysts
  as account groups assigned to this workspace (Unity Catalog grants accept
  only account groups), and, with --finance-user, that user's membership of
  the groups in --finance-groups (default finance_analysts). The user name is
  an argument so it never enters the repository. Memberships are only added.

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


def workspace_assignment(principal_id: int) -> dict[str, Any]:
    """Assigns an account group to the workspace with the least entitlement."""
    return {"principal_id": principal_id, "entitlements": ["WORKSPACE_CONSUME"]}


def finance_groups(value: str) -> list[str]:
    groups = [name.strip() for name in value.split(",") if name.strip()]
    unknown = [name for name in groups if name not in GROUPS]
    if unknown:
        raise ValueError(f"Not a platform group: {unknown}")
    return groups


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


def ensure_group(ws: Workspace, account: str, workspace_id: int, name: str) -> str:
    """An account group with this name, assigned to the workspace; returns its id."""
    proxy = ["workspace-iam-v2"]
    group = next((g for g in ws.cli_json(proxy + ["list-groups-proxy"])
                  if g.get("group_name") == name), None)
    if group is None:
        group = ws.cli_json(proxy + ["create-group-proxy", "--group-name", name,
                                     "--parent", f"accounts/{account}"])
    group_id = str(group["group_id"])
    try:
        ws.cli_json(proxy + ["get-workspace-assignment-proxy",
                             f"workspace-assignments/{group_id}"])
    except RuntimeError:
        ws.cli_json(proxy + ["create-workspace-assignment-proxy", "--parent",
                             f"accounts/{account}/workspaces/{workspace_id}", "--json",
                             json.dumps(workspace_assignment(int(group_id)))])
    return group_id


def ensure_member(ws: Workspace, group_id: str, principal_id: str) -> None:
    proxy = ["workspace-iam-v2"]
    members = ws.cli_json(proxy + ["list-direct-group-members-proxy", f"groups/{group_id}"])
    if principal_id not in {str(m.get("principal_id")) for m in members or []}:
        ws.cli_json(proxy + ["create-direct-group-member-proxy", f"groups/{group_id}",
                             principal_id])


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
    parser.add_argument("--finance-user", help="user name to add to the Finance groups")
    parser.add_argument("--finance-groups", default="finance_analysts",
                        help="comma-separated groups for --finance-user")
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
    workspace_id = ws.cli_json(["api", "get",
                                "/api/2.1/unity-catalog/current-metastore-assignment"]
                               )["workspace_id"]
    groups = {name: ensure_group(ws, account, workspace_id, name) for name in GROUPS}
    print(f"Account groups assigned to the workspace: {', '.join(groups)}")
    joined: list[str] = []
    if args.finance_user:
        users = ws.cli_json(["users", "list", "--filter", f'userName eq "{args.finance_user}"'])
        if not users:
            raise SystemExit(f"No user {args.finance_user}")
        joined = finance_groups(args.finance_groups)
        for name in joined:
            ensure_member(ws, groups[name], users[0]["id"])
        print(f"Finance test user is a member of {', '.join(joined)}")
    metastore = [row[:2] for row in ws.sql("SHOW GRANTS ON METASTORE")
                 if row[0] == args.platform_principal]
    path = write_evidence("bootstrap-admin", ws, {"platform_principal": args.platform_principal,
                                                  "metastore_grants": metastore,
                                                  "warehouse_id": ws.warehouse_id,
                                                  "domain_principals": domain,
                                                  "groups": list(groups),
                                                  "finance_user_groups": joined})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
