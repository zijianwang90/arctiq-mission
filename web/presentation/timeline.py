"""Turns evidence files into the timeline the presentation steps through.

Each stop is one business date the demo clock reached. It combines the report
check (``report-<system>-<date>.json``, written by ``scripts/check_report.py``)
with the delivery run that brought the clock there
(``clock-<system>-<date>.json``, written by ``scripts/advance_clock.py``).
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

ZERO = Decimal("0.00")


class TimelineError(ValueError):
    """An evidence file could not be read."""


def _read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise TimelineError(f"Cannot read evidence file {path.name}: {error}") from error


def _amount(value: str | None) -> Decimal:
    return ZERO if value is None else Decimal(value)


def _headline(current: dict[str, Any]) -> dict[str, Any]:
    reported, reference = current["reported"], current["reference"]
    gap = _amount(reference["freight"]) - _amount(reported["freight"])
    overstatement = _amount(reported["gross_margin"]) - _amount(reference["gross_margin"])
    return {
        "reported_freight": reported["freight"],
        "reference_freight": reference["freight"],
        "freight_gap": str(gap.quantize(ZERO)),
        "margin_overstatement": str(overstatement.quantize(ZERO)),
        # The legacy loaders and report never fail; the check scripts only
        # record a report they could read. A failure would stop the timeline.
        "errors_raised": 0,
    }


def _clock_for(folder: Path, system: str, date: str) -> dict[str, Any]:
    for owner in (system, "all"):
        path = folder / f"clock-{owner}-{date}.json"
        if path.exists():
            return _read(path)
    return {}


def legacy_timeline(folder: Path) -> dict[str, Any]:
    return timeline(folder, "legacy")


def timeline(folder: Path, system: str) -> dict[str, Any]:
    stops = []
    paths = sorted(folder.glob(f"report-{system}-*.json")) if folder.is_dir() else []
    for path in paths:
        record = _read(path)
        months = record["months"]
        current = months[-1]
        clock = _clock_for(folder, system, record["through"])
        stops.append({
            "date": record["through"],
            "current_month": current["month"],
            "status": "matches" if all(m["matches"] for m in months) else "silent_error",
            "headline": _headline(current),
            "loader": clock.get("legacy_loader"),
            "run_url": clock.get("run_url"),
            "months": months,
            "evidence": {"commit": record.get("commit"),
                         "finished_at": record.get("finished_at")},
        })
    stops.sort(key=lambda stop: stop["date"])
    return {"system": system, "stops": stops}
