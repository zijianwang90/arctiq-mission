"""Compares the domains' silver tables with the cleaning specification.

    uv run python scripts/check_silver.py --profile arctiq-free --through 2025-11-30
    uv run python scripts/check_silver.py --profile arctiq-free --through 2025-11-30 --domain finance

The expected tables are computed locally: the generator rebuilds the raw
shipment events, keeps those delivered by the clock date, and applies
``generator.cleaning``. No Databricks code is shared with the pipeline, so a
match shows the pipeline implements the documented rules exactly.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from typing import Any

from generator.cleaning import clean_shipments, normalise_sku
from generator.raw import build_raw
from generator.rng import Rng
from generator.settings import load_settings
from generator.truth import build_truth
from workspace import ROOT, Workspace, add_common_arguments, write_evidence

ORDER_LINE_COLUMNS = ("order_line_id", "order_id", "customer_id", "order_date", "sku",
                      "qty_ordered", "unit_price")
COLUMNS = ("shipment_line_id", "shipment_id", "order_line_id", "sku", "warehouse_id",
           "ship_date", "qty_shipped", "freight_cost_usd")


def expected_distribution(through: date) -> tuple[dict[str, dict], dict[str, str]]:
    """Cleaned rows and quarantined keys for the events delivered by ``through``.

    Shipment files are delivered by the UTC date of ``event_time``.
    """
    settings = load_settings()
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    raw = build_raw(truth, settings, Rng(settings.seed, "defects"))
    cutoff = through.isoformat()
    delivered = [event for event in raw.shipment_events if event["event_time"][:10] <= cutoff]
    return clean_shipments(delivered)


def expected_finance(through: date) -> dict[str, dict]:
    """Cleaned order lines for the files delivered by ``through`` (one file per order date)."""
    settings = load_settings()
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    raw = build_raw(truth, settings, Rng(settings.seed, "defects"))
    cutoff = through.isoformat()
    return {row["order_line_id"]: {**{c: row[c] for c in ORDER_LINE_COLUMNS},
                                   "sku": normalise_sku(row["sku"])}
            for row in raw.order_lines if row["order_date"] <= cutoff}


def compare(expected: dict[str, dict], actual: dict[str, dict], limit: int = 10) -> dict[str, Any]:
    missing = sorted(expected.keys() - actual.keys())
    unexpected = sorted(actual.keys() - expected.keys())
    different = []
    for key in sorted(expected.keys() & actual.keys()):
        fields = {name: {"expected": value, "actual": actual[key].get(name)}
                  for name, value in expected[key].items() if actual[key].get(name) != value}
        if fields:
            different.append({"key": key, "problem": "different", "fields": fields})
    examples = ([{"key": key, "problem": "missing"} for key in missing[:limit]]
                + [{"key": key, "problem": "unexpected"} for key in unexpected[:limit]]
                + different[:limit])[:limit]
    return {"matches": not (missing or unexpected or different), "expected": len(expected),
            "actual": len(actual), "missing": len(missing), "unexpected": len(unexpected),
            "different": len(different), "examples": examples}


def _rows(ws: Workspace, table: str, columns: tuple[str, ...]) -> dict[str, dict]:
    select = ", ".join(f"CAST({c} AS STRING)" for c in columns)
    return {row[0]: dict(zip(columns, row)) for row in ws.sql(f"SELECT {select} FROM {table}")}


def check_distribution(ws: Workspace, through: date) -> dict[str, Any]:
    cleaned, quarantined = expected_distribution(through)
    silver = "{prefix}kestrel_distribution.silver"
    actual_quarantine = {key: {"reason": reason} for key, reason in ws.sql(
        f"SELECT shipment_line_id, reason FROM {silver}.shipments_quarantine")}
    return {
        "distribution.shipments": compare(cleaned, _rows(ws, f"{silver}.shipments", COLUMNS)),
        "distribution.shipments_quarantine": compare(
            {k: {"reason": v} for k, v in quarantined.items()}, actual_quarantine),
    }


def check_finance(ws: Workspace, through: date) -> dict[str, Any]:
    actual = _rows(ws, "{prefix}kestrel_finance.silver.order_lines", ORDER_LINE_COLUMNS)
    return {"finance.order_lines": compare(expected_finance(through), actual)}


CHECKS = {"distribution": check_distribution, "finance": check_finance}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--through", type=date.fromisoformat, required=True,
                        help="business date the platform clock has reached")
    parser.add_argument("--domain", choices=(*CHECKS, "all"), default="distribution")
    args = parser.parse_args()

    ws = Workspace.connect(args)
    domains = tuple(CHECKS) if args.domain == "all" else (args.domain,)
    results: dict[str, Any] = {}
    for domain in domains:
        results.update(CHECKS[domain](ws, args.through))
    for table, result in results.items():
        status = "matches" if result["matches"] else "DIFFERS"
        print(f"{table}: {result['actual']} rows, expected {result['expected']}, {status} "
              f"(missing {result['missing']}, unexpected {result['unexpected']}, "
              f"different {result['different']})")
        for example in result["examples"]:
            print(f"  {example}")
    path = write_evidence(f"silver-{args.domain}-{args.through.isoformat()}", ws,
                          {"through": args.through.isoformat(), "tables": results})
    print(f"Evidence: {path.relative_to(ROOT)}")
    if not all(result["matches"] for result in results.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
