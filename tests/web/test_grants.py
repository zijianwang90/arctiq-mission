"""The access model the permissions diagram is drawn from: src/platform/grants.yaml, flattened."""

from __future__ import annotations

from presentation.grants import access_model


def test_every_principal_is_listed_in_file_order():
    model = access_model()
    assert [p["key"] for p in model["principals"]] == [
        "platform", "distribution_deployer", "finance_deployer",
        "distribution_engineers", "finance_engineers", "finance_analysts"]
    assert model["principals"][0] == {"key": "platform", "kind": "service_principal",
                                      "name": "Arctiq GitHub Actions"}
    assert model["principals"][-1] == {"key": "finance_analysts", "kind": "group",
                                       "name": "finance_analysts"}


def test_catalogs_and_schemas_keep_owner_and_privileges():
    objects = {(o["catalog"], o["schema"]): o for o in access_model()["objects"]}
    assert len(objects) == 10
    catalog = objects[("kestrel_finance", None)]
    assert catalog["owner"] == "platform"
    assert catalog["grants"]["finance_analysts"] == ["USE CATALOG"]
    gold = objects[("kestrel_finance", "gold")]
    assert gold["owner"] == "finance_deployer"
    assert gold["grants"]["finance_analysts"] == ["USE SCHEMA", "SELECT"]


def test_a_catalog_comes_before_its_schemas():
    names = [(o["catalog"], o["schema"]) for o in access_model()["objects"]]
    assert names[0] == ("kestrel_distribution", None)
    assert names.index(("kestrel_finance", None)) < names.index(("kestrel_finance", "raw"))
