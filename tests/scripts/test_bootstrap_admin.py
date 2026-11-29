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
