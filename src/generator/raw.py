"""Derives raw source files from the ground truth and injects defects.

Every defect is one of two kinds:

* recoverable: the raw value is malformed, but the documented cleaning rule
  reproduces the true value exactly;
* extra row: the row is not part of the truth, and the cleaning rule must drop
  it (deduplication) or quarantine it.

Each injected defect is recorded so tests can check cleaning outcomes exactly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from .rng import Rng
from .settings import Settings
from .truth import Shipment, Truth

RECOVERED = "recovered"
DEDUPLICATED = "removed_by_deduplication"
QUARANTINED = "quarantined"

INVALID_QUANTITIES = (0, -1, -2, -3, -5, -12)


@dataclass(frozen=True)
class Defect:
    kind: str
    table: str
    record_key: str
    event_id: str
    field: str
    raw_value: str
    expected_value: str
    outcome: str


@dataclass(frozen=True)
class RawData:
    shipment_events: list[dict[str, Any]]
    order_lines: list[dict[str, str]]
    defects: list[Defect]


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def currency_string(cents: int) -> str:
    return f"${cents // 100:,}.{cents % 100:02d}"


def utc_timestamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_raw(truth: Truth, settings: Settings, rng: Rng) -> RawData:
    defects: list[Defect] = []
    events = _shipment_events(truth, settings, rng, defects)
    order_lines = _order_lines(truth, settings, rng, defects)
    return RawData(events, order_lines, defects)


def _event(event_id: str, event_time: datetime, shipment: Shipment, ship_date: str,
           qty: int, freight: float | str) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "event_time": utc_timestamp(event_time),
        "shipment_line_id": shipment.shipment_line_id,
        "shipment_id": shipment.shipment_id,
        "order_line_id": shipment.order_line_id,
        "sku": shipment.sku,
        "warehouse_id": shipment.warehouse_id,
        "ship_date": ship_date,
        "qty_shipped": qty,
        "freight_cost": freight,
    }


def _offset_timestamp(rng: Rng, ship_date: date) -> str:
    """A local timestamp from the previous calendar day whose UTC date is ``ship_date``.

    Taking the local date without converting to UTC gives the wrong day, and on
    the first of a month the wrong month.
    """
    hours_behind = rng.pick((5, 6, 7, 8))
    utc_moment = datetime.combine(ship_date, time(0)) + timedelta(
        minutes=rng.int_between(0, hours_behind * 60 - 1))
    local = utc_moment - timedelta(hours=hours_behind)
    return local.strftime("%Y-%m-%dT%H:%M:%S") + f"-{hours_behind:02d}:00"


def _shipment_events(truth: Truth, settings: Settings, rng: Rng,
                     defects: list[Defect]) -> list[dict[str, Any]]:
    rates = settings.defects
    events: list[dict[str, Any]] = []

    def next_event_id() -> str:
        return f"EV-{len(events) + 1:07d}"

    def record(kind: str, key: str, event_id: str, field: str, raw: Any, expected: Any,
               outcome: str) -> None:
        defects.append(Defect(kind, "shipments", key, event_id, field, str(raw),
                              str(expected), outcome))

    for shipment in truth.shipments:
        key = shipment.shipment_line_id
        pending = []  # recoverable defects, recorded once the event id is known

        draw = rng.random()
        if draw < rates["ship_date_us_format"]:
            d = shipment.ship_date
            ship_date = f"{d.month:02d}/{d.day:02d}/{d.year}"
            pending.append(("ship_date_us_format", "ship_date", ship_date,
                            shipment.ship_date.isoformat()))
        elif draw < rates["ship_date_us_format"] + rates["ship_date_offset_timestamp"]:
            ship_date = _offset_timestamp(rng, shipment.ship_date)
            pending.append(("ship_date_offset_timestamp", "ship_date", ship_date,
                            shipment.ship_date.isoformat()))
        else:
            ship_date = shipment.ship_date.isoformat()

        freight: float | str = shipment.freight_cents / 100
        if rng.chance(rates["freight_currency_string"]):
            freight = currency_string(shipment.freight_cents)
            pending.append(("freight_currency_string", "freight_cost", freight,
                            money(shipment.freight_cents)))

        if rng.chance(rates["shipment_stale_version"]):
            stale_time = shipment.event_time - timedelta(seconds=rng.int_between(600, 4 * 3600))
            stale_qty = shipment.qty_shipped + rng.int_between(1, 3)
            stale_freight = shipment.freight_cents + rng.int_between(50, 500)
            stale_id = next_event_id()
            events.append(_event(stale_id, stale_time, shipment,
                                 shipment.ship_date.isoformat(), stale_qty,
                                 stale_freight / 100))
            record("shipment_stale_version", key, stale_id, "qty_shipped", stale_qty,
                   shipment.qty_shipped, DEDUPLICATED)

        event_id = next_event_id()
        for kind, field, raw_value, expected in pending:
            record(kind, key, event_id, field, raw_value, expected, RECOVERED)
        event = _event(event_id, shipment.event_time, shipment, ship_date,
                       shipment.qty_shipped, freight)
        events.append(event)

        if rng.chance(rates["shipment_exact_replay"]):
            events.append(dict(event))
            record("shipment_exact_replay", key, event_id, "*", event_id, event_id,
                   DEDUPLICATED)

    invalid_count = int(len(truth.shipments) * rates["invalid_quantity_rows"])
    for number in range(1, invalid_count + 1):
        source = rng.pick(truth.shipments)
        qty = rng.pick(INVALID_QUANTITIES)
        invalid = Shipment(
            shipment_line_id=f"SL-9{number:06d}",
            shipment_id=f"SH-9{number:05d}",
            order_line_id=source.order_line_id,
            sku=source.sku,
            warehouse_id=source.warehouse_id,
            ship_date=source.ship_date,
            qty_shipped=qty,
            freight_cents=source.freight_cents,
            event_time=source.event_time + timedelta(minutes=rng.int_between(1, 120)),
        )
        event_id = next_event_id()
        events.append(_event(event_id, invalid.event_time, invalid,
                             invalid.ship_date.isoformat(), qty, invalid.freight_cents / 100))
        record("invalid_quantity_rows", invalid.shipment_line_id, event_id, "qty_shipped", qty,
               "", QUARANTINED)

    rng.shuffle(events)  # files arrive out of order
    return events


SKU_VARIANTS = (
    lambda sku: sku.lower(),
    lambda sku: f" {sku}",
    lambda sku: f"{sku}  ",
    lambda sku: f" {sku.lower()} ",
)


def _order_lines(truth: Truth, settings: Settings, rng: Rng,
                 defects: list[Defect]) -> list[dict[str, str]]:
    rows = []
    for line in truth.order_lines:
        sku = line.sku
        if rng.chance(settings.defects["order_line_sku_formatting"]):
            sku = rng.pick(SKU_VARIANTS)(line.sku)
            defects.append(Defect("order_line_sku_formatting", "order_lines",
                                  line.order_line_id, "", "sku", sku, line.sku, RECOVERED))
        rows.append({
            "order_line_id": line.order_line_id,
            "order_id": line.order_id,
            "customer_id": line.customer_id,
            "order_date": line.order_date.isoformat(),
            "sku": sku,
            "qty_ordered": str(line.qty_ordered),
            "unit_price": money(line.unit_price_cents),
        })
    return rows
