"""The one-time administrator step, as a reviewable plan."""

from bootstrap_admin import grant_statements, warehouse_acl

APP_ID = "e038675b-e74f-48c7-8c94-f6d28e3a2c80"


def test_platform_principal_may_create_catalogs():
    assert grant_statements(APP_ID) == [f"GRANT CREATE CATALOG ON METASTORE TO `{APP_ID}`"]


def test_platform_principal_may_use_the_warehouse_but_not_manage_it():
    assert warehouse_acl(APP_ID) == {"access_control_list": [
        {"service_principal_name": APP_ID, "permission_level": "CAN_USE"}]}


def test_application_id_is_validated():
    import pytest

    with pytest.raises(ValueError):
        grant_statements("robert`; DROP CATALOG x; --")


def test_platform_principal_gets_the_sql_access_entitlement():
    from bootstrap_admin import entitlement_patch

    assert entitlement_patch() == {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
        "Operations": [{"op": "add", "path": "entitlements",
                        "value": [{"value": "databricks-sql-access"}]}],
    }


# Domain identities ----------------------------------------------------------------

def test_domain_deployers_and_groups_are_named_in_one_place():
    from bootstrap_admin import DOMAIN_PRINCIPALS, GROUPS

    assert DOMAIN_PRINCIPALS == ("kestrel-distribution-deployer", "kestrel-finance-deployer")
    assert GROUPS == ("distribution_engineers", "finance_engineers", "finance_analysts")


def test_a_domain_deployer_can_use_the_workspace_and_sql_but_has_no_secret():
    from bootstrap_admin import service_principal_body

    body = service_principal_body("kestrel-finance-deployer")
    assert body["displayName"] == "kestrel-finance-deployer"
    assert [e["value"] for e in body["entitlements"]] == ["workspace-access",
                                                         "databricks-sql-access"]
    assert "secret" not in str(body).lower()


def test_groups_are_account_groups_assigned_to_the_workspace():
    # Unity Catalog grants accept only account groups; a workspace-local group
    # fails with PRINCIPAL_DOES_NOT_EXIST.
    from bootstrap_admin import workspace_assignment

    assert workspace_assignment(42) == {"principal_id": 42,
                                        "entitlements": ["WORKSPACE_CONSUME"]}


def test_the_finance_user_joins_only_known_groups():
    import pytest
    from bootstrap_admin import finance_groups

    assert finance_groups("finance_analysts,finance_engineers") == \
        ["finance_analysts", "finance_engineers"]
    with pytest.raises(ValueError):
        finance_groups("admins")


def test_the_platform_principal_becomes_a_user_of_each_domain_deployer():
    from bootstrap_admin import service_principal_user_rules

    current = [{"role": "roles/servicePrincipal.manager",
                "principals": ["users/admin@example.com"]}]
    rules = service_principal_user_rules(current, APP_ID)
    assert {"role": "roles/servicePrincipal.user",
            "principals": [f"servicePrincipals/{APP_ID}"]} in rules
    assert current[0] in rules
    assert service_principal_user_rules(rules, APP_ID) == rules  # idempotent
