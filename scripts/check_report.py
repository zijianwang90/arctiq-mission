"""Compares a month-end report in the workspace with the reference answers.

    uv run python scripts/check_report.py --profile arctiq-free --system legacy

The reference answers are recomputed from the generator's ground truth as of
the clock date, without any Databricks code. Each month is reported as matching or not, with
the difference, so the page can show a report that looks normal but is wrong.
"""

from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal

from check_silver import compare
from generator.raw import money
from generator.reference import month_end_margin, monthly_totals
from generator.rng import Rng
from generator.settings import load_settings
from generator.truth import build_truth
from workspace import ROOT, Workspace, add_common_arguments, write_evidence

REPORTS = {
    "legacy": "{prefix}kestrel_legacy.shared_db.month_end_report",
    "platform": "{prefix}kestrel_finance.gold.month_end_margin",
}
MEASURES = ("revenue", "cogs", "freight", "gross_margin")


def load_reference(through: date | None) -> dict[str, dict[str, Decimal]]:
    """Monthly reference totals from the ground truth, as of a business date."""
    settings = load_settings()
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    cents = {"revenue": "revenue_cents", "cogs": "cogs_cents", "freight": "freight_cents",
             "gross_margin": "gross_margin_cents"}
    return {row.month: {m: Decimal(getattr(row, field)) / 100 for m, field in cents.items()}
            for row in monthly_totals(month_end_margin(truth, through))}


DETAIL = ("month", "region", "category", "revenue", "cogs", "freight", "gross_margin", "margin_pct")


def reference_detail(through: date | None) -> dict[str, dict[str, str]]:
    """Reference rows at the report's grain, keyed ``month|region|category``."""
    settings = load_settings()
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    return {f"{r.month}|{r.region}|{r.category}": {
        "month": r.month, "region": r.region, "category": r.category,
        "revenue": money(r.revenue_cents), "cogs": money(r.cogs_cents),
        "freight": money(r.freight_cents), "gross_margin": money(r.gross_margin_cents),
        "margin_pct": str(r.margin_pct)} for r in month_end_margin(truth, through)}


def check_detail(ws: Workspace, table: str, through: date | None) -> dict:
    """Compares every report cell, including the margin percentage."""
    select = ", ".join(f"CAST({c} AS STRING)" for c in DETAIL)
    actual = {f"{r[0]}|{r[1]}|{r[2]}": dict(zip(DETAIL, r))
              for r in ws.sql(f"SELECT {select} FROM {table}")}
    return compare(reference_detail(through), actual)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--system", choices=tuple(REPORTS), default="legacy")
    parser.add_argument("--through", type=date.fromisoformat,
                        help="business date the clock has reached (default: whole year)")
    args = parser.parse_args()

    reference = load_reference(args.through)
    ws = Workspace.connect(args)
    columns = ", ".join(f"CAST(SUM({m}) AS STRING)" for m in MEASURES)
    rows = ws.sql(f"SELECT month, {columns} FROM {REPORTS[args.system]} "
                  "GROUP BY month ORDER BY month")

    months = []
    for month, *values in rows:
        reported = {m: Decimal(v) if v is not None else None for m, v in zip(MEASURES, values)}
        expected = reference[month]
        difference = {m: str((reported[m] or 0) - expected[m]) for m in MEASURES}
        matches = all(reported[m] == expected[m] for m in MEASURES)
        months.append({"month": month, "matches": matches,
                       "reported": {m: None if v is None else str(v) for m, v in reported.items()},
                       "reference": {m: str(v) for m, v in expected.items()},
                       "difference": difference})
        note = "matches" if matches else (
            "DIFFERS: " + ", ".join(f"{m} {difference[m]}" for m in MEASURES
                                    if difference[m] != "0.00" or reported[m] is None)
            + ("; freight is NULL" if reported["freight"] is None else ""))
        print(f"{month}  revenue {reported['revenue']:>14}  gross margin "
              f"{reported['gross_margin']:>14}  {note}")

    mismatched = [m["month"] for m in months if not m["matches"]]
    print(f"{len(months)} months, {len(mismatched)} differ from the reference")
    detail = None
    if args.system == "platform":
        detail = check_detail(ws, REPORTS[args.system], args.through)
        print(f"{detail['actual']} report cells, expected {detail['expected']}: "
              + ("all match" if detail["matches"] else
                 f"missing {detail['missing']}, unexpected {detail['unexpected']}, "
                 f"different {detail['different']}"))
        for example in detail["examples"]:
            print(f"  {example}")
    suffix = f"-{args.through.isoformat()}" if args.through else ""
    path = write_evidence(f"report-{args.system}{suffix}", ws, {
        "system": args.system, "through": args.through.isoformat() if args.through else None,
        "months": months, "mismatched_months": mismatched, "detail": detail})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
