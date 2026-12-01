"""What a user may read follows from grants.yaml and the user's groups."""

from check_permissions import PROBES, expected_access, outcome, redact
from reconcile_grants import load_grants


def test_every_schema_in_grants_has_a_probe_table():
    spec = load_grants()
    schemas = {f"{c}.{s}" for c, config in spec["catalogs"].items() for s in config["schemas"]}
    assert set(PROBES) == schemas


def test_a_finance_analyst_reads_only_gold():
    expected = expected_access(load_grants(), {"finance_analysts"})
    assert {name for name, allowed in expected.items() if allowed} == {"kestrel_finance.gold"}


def test_a_finance_engineer_reads_finance_and_shared_but_not_distribution_internals():
    expected = expected_access(load_grants(), {"finance_engineers"})
    allowed = {name for name, ok in expected.items() if ok}
    assert allowed == {"kestrel_finance.raw", "kestrel_finance.silver", "kestrel_finance.gold",
                       "kestrel_distribution.shared"}


def test_outcomes_tell_denials_from_other_errors():
    assert outcome(None) == "allowed"
    assert outcome("[INSUFFICIENT_PERMISSIONS] User does not have USE SCHEMA") == "denied"
    assert outcome("PERMISSION_DENIED: User does not have USE CATALOG on Catalog") == "denied"
    assert outcome("[TABLE_OR_VIEW_NOT_FOUND] x") == "error"


def test_the_user_name_is_removed_from_error_messages():
    error = "Principal 'someone@example.com' does not have USE CATALOG on Catalog 'x'."
    assert redact(error, "someone@example.com") == \
        "Principal '<signed-in user>' does not have USE CATALOG on Catalog 'x'."
    assert redact(None, "someone@example.com") is None
