"""Writes generated data, defect records, reference answers, and the manifest.

Files are written with fixed column order, ``\\n`` line endings, and UTF-8, so
the same inputs produce byte-identical files on any platform.
"""

from __future__ import annotations

import csv
import hashlib
import json
import platform
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from .raw import RawData, money
from .reference import MarginRow
from .settings import Settings
from .truth import Truth

GENERATOR_VERSION = "2"


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _margin_rows(rows: list[MarginRow]) -> list[list[str]]:
    return [[row.month, row.region, row.category, money(row.revenue_cents),
             money(row.cogs_cents), money(row.freight_cents), money(row.gross_margin_cents),
             str(row.margin_pct)] for row in rows]


MARGIN_HEADER = ("month", "region", "category", "revenue", "cogs", "freight",
                 "gross_margin", "margin_pct")


def write_all(out: Path, settings: Settings, truth: Truth, raw: RawData,
              margin: list[MarginRow], monthly: list[MarginRow]) -> dict[str, Any]:
    files: list[Path] = []

    def csv_file(relative: str, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> None:
        path = out / relative
        _write_csv(path, header, rows)
        files.append(path)

    # Distribution raw inputs
    csv_file("raw/distribution/warehouses.csv",
             ("warehouse_id", "warehouse_name", "city", "state", "region"),
             ((w.warehouse_id, w.warehouse_name, w.city, w.state, w.region)
              for w in truth.warehouses))
    # One file per arrival day (UTC date of event_time), so a demo clock can
    # deliver files up to a chosen date. Order within a day is preserved.
    events_by_day: dict[str, list[str]] = defaultdict(list)
    for event in raw.shipment_events:
        events_by_day[event["event_time"][:10]].append(
            json.dumps(event, separators=(",", ":")) + "\n")
    for day, lines in sorted(events_by_day.items()):
        path = out / f"raw/distribution/shipments/{day}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.writelines(lines)
        files.append(path)

    # Finance raw inputs
    csv_file("raw/finance/customers.csv", ("customer_id", "customer_name", "segment"),
             ((c.customer_id, c.customer_name, c.segment) for c in truth.customers))
    csv_file("raw/finance/products.csv",
             ("sku", "product_name", "category", "list_price", "standard_unit_cost"),
             ((p.sku, p.product_name, p.category, money(p.list_price_cents),
               money(p.standard_cost_cents)) for p in truth.products))
    header = ("order_line_id", "order_id", "customer_id", "order_date", "sku", "qty_ordered",
              "unit_price")
    lines_by_day: dict[str, list[list[str]]] = defaultdict(list)
    for row in raw.order_lines:
        lines_by_day[row["order_date"]].append([row[column] for column in header])
    for day, rows in sorted(lines_by_day.items()):
        csv_file(f"raw/finance/order_lines/{day}.csv", header, rows)

    # Ground truth for tables that contain defects
    csv_file("truth/shipments.csv",
             ("shipment_line_id", "shipment_id", "order_line_id", "sku", "warehouse_id",
              "ship_date", "qty_shipped", "freight_cost"),
             ((s.shipment_line_id, s.shipment_id, s.order_line_id, s.sku, s.warehouse_id,
               s.ship_date.isoformat(), s.qty_shipped, money(s.freight_cents))
              for s in truth.shipments))
    csv_file("truth/order_lines.csv", header,
             ((o.order_line_id, o.order_id, o.customer_id, o.order_date.isoformat(), o.sku,
               o.qty_ordered, money(o.unit_price_cents)) for o in truth.order_lines))

    # Injected defects and their expected cleaning outcomes
    csv_file("defects.csv",
             ("kind", "table", "record_key", "event_id", "field", "raw_value",
              "expected_value", "outcome"),
             ((d.kind, d.table, d.record_key, d.event_id, d.field, d.raw_value,
               d.expected_value, d.outcome) for d in raw.defects))

    # Reference answers
    csv_file("reference/month_end_margin.csv", MARGIN_HEADER, _margin_rows(margin))
    csv_file("reference/monthly_totals.csv", ("month", "revenue", "cogs", "freight",
                                              "gross_margin", "margin_pct"),
             (row[:1] + row[3:] for row in _margin_rows(monthly)))

    annual = [sum(getattr(row, field) for row in monthly)
              for field in ("revenue_cents", "cogs_cents", "freight_cents")]
    manifest = {
        "generator_version": GENERATOR_VERSION,
        "seed": settings.seed,
        "settings": settings.raw,
        "row_counts": {
            "warehouses": len(truth.warehouses),
            "customers": len(truth.customers),
            "products": len(truth.products),
            "order_lines": len(truth.order_lines),
            "shipment_lines_true": len(truth.shipments),
            "shipment_events_raw": len(raw.shipment_events),
        },
        "defect_counts": dict(sorted(Counter(d.kind for d in raw.defects).items())),
        "annual_totals": {
            "revenue": money(annual[0]),
            "cogs": money(annual[1]),
            "freight": money(annual[2]),
            "gross_margin": money(annual[0] - annual[1] - annual[2]),
        },
        "checksums": {path.relative_to(out).as_posix(): _sha256(path) for path in files},
        "run": {"python": platform.python_version()},  # informational, not hashed
    }
    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest
