from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from generator.cli import generate


@dataclass
class Generated:
    out: Path
    manifest: dict[str, Any]

    def csv(self, relative: str) -> list[dict[str, str]]:
        """Reads a CSV file, or every CSV file in a directory in name order."""
        path = self.out / relative
        rows: list[dict[str, str]] = []
        for file in sorted(path.glob("*.csv")) if path.is_dir() else [path]:
            with file.open(encoding="utf-8", newline="") as handle:
                rows.extend(csv.DictReader(handle))
        return rows

    def events(self) -> list[dict[str, Any]]:
        events = []
        for file in sorted((self.out / "raw/distribution/shipments").glob("*.jsonl")):
            with file.open(encoding="utf-8") as handle:
                events.extend(json.loads(line) for line in handle)
        return events


@pytest.fixture(scope="session")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Generated:
    out = tmp_path_factory.mktemp("generated")
    return Generated(out, generate(out))
