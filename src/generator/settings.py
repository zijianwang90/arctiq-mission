"""Loads and validates generator settings from TOML."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = Path(__file__).with_name("config.toml")

DEFECT_KEYS = (
    "shipment_exact_replay",
    "shipment_stale_version",
    "ship_date_us_format",
    "ship_date_offset_timestamp",
    "freight_currency_string",
    "invalid_quantity_rows",
    "order_line_sku_formatting",
)


@dataclass(frozen=True)
class Settings:
    seed: int
    start_date: date
    end_date: date
    customers: int
    skus: int
    order_lines: int
    unshipped_rate: float
    split_rate: float
    defects: dict[str, float]
    raw: dict[str, Any]  # the parsed file, echoed into the manifest

    @property
    def last_order_date(self) -> date:
        return self.end_date - timedelta(days=7)


def load_settings(path: Path = DEFAULT_CONFIG, seed: int | None = None) -> Settings:
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    if seed is not None:
        raw["seed"] = seed

    defects = {key: float(raw["defects"][key]) for key in DEFECT_KEYS}
    unknown = set(raw["defects"]) - set(DEFECT_KEYS)
    if unknown:
        raise ValueError(f"Unknown defect settings: {sorted(unknown)}")
    ship_date_rate = defects["ship_date_us_format"] + defects["ship_date_offset_timestamp"]
    if not all(0 <= rate <= 1 for rate in defects.values()) or ship_date_rate > 1:
        raise ValueError("Defect rates must be between 0 and 1")

    settings = Settings(
        seed=int(raw["seed"]),
        start_date=date.fromisoformat(raw["start_date"]),
        end_date=date.fromisoformat(raw["end_date"]),
        customers=int(raw["volumes"]["customers"]),
        skus=int(raw["volumes"]["skus"]),
        order_lines=int(raw["volumes"]["order_lines"]),
        unshipped_rate=float(raw["shape"]["unshipped_rate"]),
        split_rate=float(raw["shape"]["split_rate"]),
        defects=defects,
        raw=raw,
    )
    if settings.last_order_date < settings.start_date:
        raise ValueError("end_date must be at least seven days after start_date")
    return settings
