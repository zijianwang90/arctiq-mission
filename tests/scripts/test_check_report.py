"""Reference answers for checking a month-end report at its full grain."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal

from check_report import REPORTS, load_reference, reference_detail


def test_platform_report_is_registered():
    assert REPORTS["platform"] == "{prefix}kestrel_finance.gold.month_end_margin"


def test_detail_rows_are_keyed_by_month_region_and_category():
    detail = reference_detail(date(2025, 12, 10))
    key = next(iter(detail))
    assert len(key.split("|")) == 3
    row = detail[key]
    assert set(row) == {"month", "region", "category", "revenue", "cogs", "freight",
                        "gross_margin", "margin_pct"}
    assert Decimal(row["gross_margin"]) == (Decimal(row["revenue"]) - Decimal(row["cogs"])
                                            - Decimal(row["freight"]))
    assert len(row["margin_pct"].split(".")[1]) == 4


def test_detail_rows_add_up_to_the_monthly_reference():
    through = date(2025, 12, 10)
    totals: dict[str, Decimal] = defaultdict(Decimal)
    for row in reference_detail(through).values():
        totals[row["month"]] += Decimal(row["freight"])
    monthly = load_reference(through)
    assert dict(totals) == {month: values["freight"] for month, values in monthly.items()}
