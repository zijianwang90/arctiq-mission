"""Reference answers for the month-end margin report.

This calculation applies the agreed business rules directly to the ground
truth. It shares no code with the Databricks pipelines, so it can check both
the report and the Genie answers.

* Revenue: qty_shipped x unit_price, recognised in the ship_date month (UTC).
* COGS: qty_shipped x standard_unit_cost.
* Freight: the shipment line's freight cost.
* Gross margin: revenue - COGS - freight.
* Region: the shipping warehouse's region.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .truth import Truth


@dataclass(frozen=True)
class MarginRow:
    month: str
    region: str
    category: str
    revenue_cents: int
    cogs_cents: int
    freight_cents: int

    @property
    def gross_margin_cents(self) -> int:
        return self.revenue_cents - self.cogs_cents - self.freight_cents

    @property
    def margin_pct(self) -> Decimal:
        return margin_pct(self.gross_margin_cents, self.revenue_cents)


def margin_pct(margin_cents: int, revenue_cents: int) -> Decimal:
    """Gross margin as a fraction of revenue, rounded half up to four places."""
    return (Decimal(margin_cents) / Decimal(revenue_cents)).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP)


def month_end_margin(truth: Truth, through: date | None = None) -> list[MarginRow]:
    """Report rows, optionally as of a business date (shipments with ship_date <= through)."""
    order_lines = {line.order_line_id: line for line in truth.order_lines}
    products = {product.sku: product for product in truth.products}
    regions = {warehouse.warehouse_id: warehouse.region for warehouse in truth.warehouses}

    totals: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    for shipment in truth.shipments:
        if through is not None and shipment.ship_date > through:
            continue
        line = order_lines[shipment.order_line_id]
        product = products[line.sku]
        key = (shipment.ship_date.strftime("%Y-%m"), regions[shipment.warehouse_id],
               product.category)
        cell = totals[key]
        cell[0] += shipment.qty_shipped * line.unit_price_cents
        cell[1] += shipment.qty_shipped * product.standard_cost_cents
        cell[2] += shipment.freight_cents
    return [MarginRow(*key, *values) for key, values in sorted(totals.items())]


def monthly_totals(rows: list[MarginRow]) -> list[MarginRow]:
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        cell = totals[row.month]
        cell[0] += row.revenue_cents
        cell[1] += row.cogs_cents
        cell[2] += row.freight_cents
    return [MarginRow(month, "All", "All", *values) for month, values in sorted(totals.items())]
