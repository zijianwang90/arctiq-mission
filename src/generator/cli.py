"""Command line entry point: ``uv run kestrel-generate``."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .output import write_all
from .raw import build_raw
from .reference import month_end_margin, monthly_totals
from .rng import Rng
from .settings import DEFAULT_CONFIG, load_settings
from .truth import build_truth

EXPECTED_CHECKSUMS = Path(__file__).with_name("expected_checksums.json")


def generate(out: Path, config: Path = DEFAULT_CONFIG, seed: int | None = None) -> dict[str, Any]:
    settings = load_settings(config, seed)
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    raw = build_raw(truth, settings, Rng(settings.seed, "defects"))
    margin = month_end_margin(truth)
    return write_all(out, settings, truth, raw, margin, monthly_totals(margin))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate Kestrel synthetic data.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--out", type=Path, default=Path("data/generated"))
    parser.add_argument("--seed", type=int, help="override the seed in the config file")
    parser.add_argument("--update-expected", action="store_true",
                        help="record this run's checksums as the committed expectation")
    args = parser.parse_args(argv)

    manifest = generate(args.out, args.config, args.seed)
    if args.update_expected:
        EXPECTED_CHECKSUMS.write_text(json.dumps(manifest["checksums"], indent=2) + "\n",
                                      encoding="utf-8")

    print(f"Wrote {args.out} with seed {manifest['seed']}")
    for name, count in manifest["row_counts"].items():
        print(f"  {name:<22}{count:>8}")
    print("  defects:")
    for name, count in manifest["defect_counts"].items():
        print(f"    {name:<30}{count:>6}")
    print("  annual totals:")
    for name, value in manifest["annual_totals"].items():
        print(f"    {name:<14}{value:>16}")


if __name__ == "__main__":
    main()
