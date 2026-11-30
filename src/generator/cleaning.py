"""Executable specification of the documented cleaning rules.

The Databricks pipelines must produce the same outcome. Tests use these
functions to prove the generator's defects are cleanable as documented, and
scripts/check_silver.py uses them to compute the silver tables a pipeline
should produce. The platform itself never imports them.

Shipments (Distribution):
1. Deduplicate: keep one event per shipment_line_id, latest by event_time
   (ties broken by event_id).
2. Quarantine rows with qty_shipped <= 0.
3. Parse ship_date: YYYY-MM-DD, MM/DD/YYYY, or an ISO timestamp with offset,
   converted to UTC before taking the date.
4. Parse freight_cost: a number or a "$1,234.50" string, as a decimal in
   freight_cost_usd, which names the currency.

Order lines (Finance):
5. Normalise sku with trim and upper case.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any


def parse_ship_date(value: str) -> date:
    if "/" in value:
        month, day, year = value.split("/")
        return date(int(year), int(month), int(day))
    if "T" in value:
        return datetime.fromisoformat(value).astimezone(timezone.utc).date()
    return date.fromisoformat(value)


def parse_money(value: Any) -> Decimal:
    if isinstance(value, str):
        value = value.replace("$", "").replace(",", "")
    return Decimal(str(value)).quantize(Decimal("0.01"))


def clean_shipments(events: list[dict[str, Any]]) -> tuple[dict[str, dict], dict[str, str]]:
    """Returns cleaned rows and quarantined shipment_line_id -> reason."""
    latest: dict[str, dict[str, Any]] = {}
    for event in events:
        key = event["shipment_line_id"]
        current = latest.get(key)
        if current is None or (event["event_time"], event["event_id"]) > (
                current["event_time"], current["event_id"]):
            latest[key] = event

    cleaned: dict[str, dict] = {}
    quarantined: dict[str, str] = {}
    for key, event in latest.items():
        if int(event["qty_shipped"]) <= 0:
            quarantined[key] = "non_positive_quantity"
            continue
        cleaned[key] = {
            "shipment_line_id": key,
            "shipment_id": event["shipment_id"],
            "order_line_id": event["order_line_id"],
            "sku": event["sku"],
            "warehouse_id": event["warehouse_id"],
            "ship_date": parse_ship_date(event["ship_date"]).isoformat(),
            "qty_shipped": str(int(event["qty_shipped"])),
            "freight_cost_usd": str(parse_money(event["freight_cost"])),
        }
    return cleaned, quarantined


def normalise_sku(value: str) -> str:
    return value.strip().upper()
