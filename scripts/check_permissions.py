"""Checks, as the signed-in user, that each schema is readable exactly as grants.yaml says.

    uv run python scripts/check_permissions.py --target ci --profile <finance user profile>

The expected result for each schema follows from src/platform/grants.yaml and
the groups of the signed-in user: readable with USE CATALOG, USE SCHEMA, and
SELECT, denied otherwise. The script reads one table from every schema and
compares. With --genie it also asks the Genie space one question. Run it as
the Finance test user, not as an administrator, so the result shows what that
user can do.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from reconcile_grants import load_grants, normalise
from workspace import ROOT, Workspace, add_common_arguments, write_evidence

PROBES = {
    "kestrel_distribution.raw": "shipment_events",
    "kestrel_distribution.silver": "shipments",
    "kestrel_distribution.silver_candidate": "shipments",
    "kestrel_distribution.shared": "shipments_v1",
    "kestrel_distribution.shared_candidate": "shipments_v1",
    "kestrel_finance.raw": "order_lines",
    "kestrel_finance.silver": "order_lines",
    "kestrel_finance.gold": "month_end_margin",
}
DENIED = ("INSUFFICIENT_PERMISSIONS", "PERMISSION_DENIED", "does not have")
READ = {"SELECT", "ALL PRIVILEGES"}


def _holds(grants: dict[str, list[str]], keys: set[str], privileges: set[str]) -> bool:
    return any(normalise(p) in privileges for key in keys for p in grants.get(key, []))


def expected_access(spec: dict[str, Any], groups: set[str]) -> dict[str, bool]:
    keys = {key for key, principal in spec["principals"].items()
            if principal.get("group") in groups}
    expected = {}
    for catalog, config in spec["catalogs"].items():
        use_catalog = _holds(config.get("grants", {}), keys, {"USE CATALOG", "ALL PRIVILEGES"})
        for schema, schema_config in config["schemas"].items():
            grants = schema_config.get("grants", {})
            expected[f"{catalog}.{schema}"] = (use_catalog
                                               and _holds(grants, keys, {"USE SCHEMA"} | READ)
                                               and _holds(grants, keys, READ))
    return expected


def outcome(error: str | None) -> str:
    if error is None:
        return "allowed"
    return "denied" if any(marker in error for marker in DENIED) else "error"


def redact(error: str | None, user: str) -> str | None:
    """Databricks names the principal in a denial; the evidence keeps only the reason."""
    return error.replace(user, "<signed-in user>") if error else error


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--genie", action="store_true", help="also ask the Genie space")
    args = parser.parse_args()

    ws = Workspace.connect(args)
    me = ws.cli_json(["current-user", "me"])
    groups = {group["display"] for group in me.get("groups", [])}
    print(f"Checking as {me['userName']}, groups {sorted(groups)}")
    expected = expected_access(load_grants(), groups)
    results, wrong = [], 0
    for schema, table in PROBES.items():
        name = f"{ws.prefix}{schema}.{table}"
        try:
            ws.sql(f"SELECT 1 FROM {name} LIMIT 1")
            error = None
        except RuntimeError as failure:
            error = redact(str(failure).splitlines()[-1], me["userName"])
        found = outcome(error)
        want = "allowed" if expected[schema] else "denied"
        ok = found == want
        wrong += not ok
        results.append({"object": name, "expected": want, "actual": found, "ok": ok,
                        "error": error})
        print(f"{'OK  ' if ok else 'FAIL'} {name}: expected {want}, {found}")

    genie = None
    if args.genie:
        from ai_eval import check_answer, load_questions
        from genie_space import load_space, ours
        from run_ai_eval import ask

        spaces = ours(ws.cli_json(["api", "get", "/api/2.0/genie/spaces?page_size=100"])
                      .get("spaces", []), load_space()["title"])
        question = load_questions()[0]
        if not spaces:
            genie = {"ok": False, "reason": "no Genie space is visible to this user"}
        else:
            answer = ask(ws, spaces[0]["space_id"], question["question"])
            check = check_answer(question["expected"], answer["result"],
                                 tolerance=question["tolerance"])
            genie = {"ok": check["passed"], "question": question["question"],
                     "text": answer["text"], "sql": answer["sql"], **check}
        wrong += not genie["ok"]
        print(f"{'OK  ' if genie['ok'] else 'FAIL'} Genie: {genie.get('text') or genie['reason']}")

    # The user name is the operator's own account; keep it out of the evidence.
    path = write_evidence("permissions", ws, {"groups": sorted(groups), "results": results,
                                              "genie": genie, "wrong": wrong})
    print(f"Evidence: {path.relative_to(ROOT)}")
    if wrong:
        sys.exit(f"{wrong} checks differ from grants.yaml")


if __name__ == "__main__":
    main()
