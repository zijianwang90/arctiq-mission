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
        with (self.out / relative).open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))

    def events(self) -> list[dict[str, Any]]:
        with (self.out / "raw/distribution/shipments.jsonl").open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle]


@pytest.fixture(scope="session")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Generated:
    out = tmp_path_factory.mktemp("generated")
    return Generated(out, generate(out))
