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


def test_group_membership_patch_adds_one_member():
    from bootstrap_admin import add_member_patch

    assert add_member_patch("123") == {
        "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
        "Operations": [{"op": "add", "path": "members", "value": [{"value": "123"}]}]}


def test_the_platform_principal_becomes_a_user_of_each_domain_deployer():
    from bootstrap_admin import service_principal_user_rules

    current = [{"role": "roles/servicePrincipal.manager",
                "principals": ["users/admin@example.com"]}]
    rules = service_principal_user_rules(current, APP_ID)
    assert {"role": "roles/servicePrincipal.user",
            "principals": [f"servicePrincipals/{APP_ID}"]} in rules
    assert current[0] in rules
    assert service_principal_user_rules(rules, APP_ID) == rules  # idempotent
