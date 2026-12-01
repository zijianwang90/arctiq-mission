"""Grants are reconciled: the workspace is made to match src/platform/grants.yaml."""

from __future__ import annotations

import pytest

from reconcile_grants import (
    actual_privileges,
    desired_state,
    load_grants,
    plan,
    quote,
)

IDS = {"platform": "app-platform", "distribution_deployer": "app-dist",
       "finance_deployer": "app-fin", "distribution_engineers": "distribution_engineers",
       "finance_engineers": "finance_engineers", "finance_analysts": "finance_analysts"}


@pytest.fixture(scope="module")
def desired():
    return desired_state(load_grants(), IDS, "")


# The committed model --------------------------------------------------------------

def test_every_catalog_and_schema_has_an_owner(desired):
    assert all(item["owner"] for item in desired.values())
    assert desired["kestrel_distribution"]["owner"] == "app-platform"
    assert desired["kestrel_distribution.silver"]["owner"] == "app-dist"
    assert desired["kestrel_finance.gold"]["owner"] == "app-fin"


def test_finance_reads_distribution_only_through_shared(desired):
    finance = {"app-fin", "finance_engineers", "finance_analysts"}
    for name, item in desired.items():
        if not name.startswith("kestrel_distribution."):
            continue
        holders = set(item["privileges"]) | {item["owner"]}
        if name == "kestrel_distribution.shared":
            assert {"app-fin", "finance_engineers"} <= holders
        else:
            assert not finance & holders, name


def test_finance_analysts_read_only_gold(desired):
    holding = {name for name, item in desired.items() if "finance_analysts" in item["privileges"]}
    assert holding == {"kestrel_finance", "kestrel_finance.gold"}
    assert desired["kestrel_finance.gold"]["privileges"]["finance_analysts"] == \
        {"USE SCHEMA", "SELECT"}


def test_distribution_cannot_write_its_published_interface(desired):
    shared = desired["kestrel_distribution.shared"]
    assert shared["owner"] == "app-platform"
    assert shared["privileges"]["app-dist"] == {"USE SCHEMA", "SELECT"}


def test_the_catalog_prefix_applies_to_every_name():
    names = desired_state(load_grants(), IDS, "dev_")
    assert all(name.startswith("dev_kestrel_") for name in names)


def test_an_unknown_principal_is_an_error():
    with pytest.raises(KeyError):
        desired_state(load_grants(), {"platform": "x"}, "")


# Reading the workspace ------------------------------------------------------------

def test_only_privileges_granted_on_the_object_itself_are_counted():
    rows = [["app-dist", "USE_CATALOG", "CATALOG", "kestrel_distribution"],
            ["app-dist", "SELECT", "SCHEMA", "kestrel_distribution.silver"],
            ["finance_analysts", "ALL PRIVILEGES", "CATALOG", "kestrel_distribution"]]
    assert actual_privileges(rows, "kestrel_distribution.silver") == {"app-dist": {"SELECT"}}
    assert actual_privileges(rows, "kestrel_distribution") == {
        "app-dist": {"USE CATALOG"}, "finance_analysts": {"ALL PRIVILEGES"}}


# Planning changes -------------------------------------------------------------------

def item(owner="app-dist", **privileges):
    return {"type": "SCHEMA", "owner": owner,
            "privileges": {k: set(v) for k, v in privileges.items()}}


def test_matching_state_needs_no_changes():
    wanted = item(finance_engineers=["SELECT"])
    assert plan("c.s", wanted, "app-dist", {"finance_engineers": {"SELECT"}}) == []


def test_missing_privileges_are_granted_and_extra_ones_revoked():
    wanted = item(finance_engineers=["USE SCHEMA", "SELECT"])
    statements = plan("c.s", wanted, "app-dist",
                      {"finance_engineers": {"SELECT", "MODIFY"}, "someone": {"SELECT"}})
    assert statements == [
        "GRANT USE SCHEMA ON SCHEMA c.s TO `finance_engineers`",
        "REVOKE MODIFY ON SCHEMA c.s FROM `finance_engineers`",
        "REVOKE SELECT ON SCHEMA c.s FROM `someone`",
    ]


def test_a_different_owner_is_changed_first():
    statements = plan("c.s", item(), "app-platform", {})
    assert statements == ["ALTER SCHEMA c.s OWNER TO `app-dist`"]


def test_principal_names_are_quoted_safely():
    assert quote("finance_analysts") == "`finance_analysts`"
    with pytest.raises(ValueError):
        quote("x`; DROP CATALOG y; --")
