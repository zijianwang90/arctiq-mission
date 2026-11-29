# Databricks notebook source
# Simulated source systems for the demo.
#
# Regenerates the synthetic data from the committed generator and seed, refuses
# to continue unless every file matches the committed checksums, and delivers
# files into each system's landing volume:
#
# * always: reference files (warehouses, customers, products);
# * with `through`: every daily file up to that business date that the volume
#   does not already have, so the clock only moves forward;
# * for the legacy system: runs the teams' COPY INTO loaders. `legacy_loader`
#   v2 is Distribution's release that writes freight_cost_usd.
#
# Running inside the workspace avoids uploading about 1,300 files one at a time
# from a laptop.

# COMMAND ----------

import json
import platform
import shutil
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path


def param(name: str) -> str:
    return dbutils.widgets.get(name).strip()  # noqa: F821 - provided by Databricks


src_root = Path(param("src_root"))
prefix = param("catalog_prefix")
through = date.fromisoformat(param("through")) if param("through") else None
systems = ("platform", "legacy") if param("system") == "all" else (param("system"),)
loader = param("legacy_loader")
if loader not in ("v1", "v2") or not set(systems) <= {"platform", "legacy"}:
    raise ValueError(f"Unsupported system {systems} or legacy_loader {loader}")

sys.path.insert(0, str(src_root))
from generator.cli import EXPECTED_CHECKSUMS, generate  # noqa: E402

started = time.monotonic()

# COMMAND ----------

generated = Path(tempfile.mkdtemp())
manifest = generate(generated)
expected = json.loads(EXPECTED_CHECKSUMS.read_text(encoding="utf-8"))
different = sorted(name for name in expected.keys() | manifest["checksums"].keys()
                   if expected.get(name) != manifest["checksums"].get(name))
if different:
    raise RuntimeError(f"{len(different)} generated files differ from expected_checksums.json, "
                       f"for example {different[:3]}")

# COMMAND ----------

DISTRIBUTION = f"/Volumes/{prefix}kestrel_distribution/raw/landing"
FINANCE = f"/Volumes/{prefix}kestrel_finance/raw/landing"
LEGACY = f"/Volumes/{prefix}kestrel_legacy/shared_db/landing"
REFERENCE_FILES = ("raw/distribution/warehouses.csv", "raw/finance/customers.csv",
                   "raw/finance/products.csv")
DAILY_SOURCES = {"shipments": "raw/distribution/shipments",
                 "order_lines": "raw/finance/order_lines"}
TARGETS = {
    "platform": {
        "reference": {"raw/distribution/warehouses.csv": f"{DISTRIBUTION}/reference",
                      "raw/finance/customers.csv": f"{FINANCE}/reference",
                      "raw/finance/products.csv": f"{FINANCE}/reference"},
        "shipments": f"{DISTRIBUTION}/shipments",
        "order_lines": f"{FINANCE}/order_lines",
    },
    "legacy": {
        "reference": {name: f"{LEGACY}/reference" for name in REFERENCE_FILES},
        "shipments": f"{LEGACY}/shipments",
        "order_lines": f"{LEGACY}/order_lines",
    },
}


def copy_all(pairs: list[tuple[Path, Path]]) -> None:
    for directory in {target.parent for _, target in pairs}:
        directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(lambda pair: shutil.copyfile(*pair), pairs))


def daily_files(source: str) -> list[str]:
    if through is None:
        return []
    return sorted(path.name for path in (generated / DAILY_SOURCES[source]).iterdir()
                  if date.fromisoformat(path.stem) <= through)


delivered = {}
for system in systems:
    targets = TARGETS[system]
    copy_all([(generated / name, Path(folder) / Path(name).name)
              for name, folder in targets["reference"].items()])
    counts = {}
    for source in DAILY_SOURCES:
        folder = Path(targets[source])
        present = {path.name for path in folder.iterdir()} if folder.exists() else set()
        missing = [name for name in daily_files(source) if name not in present]
        copy_all([(generated / DAILY_SOURCES[source] / name, folder / name) for name in missing])
        counts[source] = len(missing)
    delivered[system] = counts

# COMMAND ----------


def run_sql(path: Path, replacements: dict[str, str]) -> dict[str, int]:
    text = path.read_text(encoding="utf-8").replace("{prefix}", prefix)
    for key, value in replacements.items():
        text = text.replace(key, value)
    statement = "\n".join(line for line in text.splitlines()
                          if not line.strip().startswith("--")).strip().rstrip(";")
    row = spark.sql(statement).collect()[0].asDict()  # noqa: F821 - provided by Databricks
    return {key: int(value) for key, value in row.items() if value is not None}


loaded = {}
if "legacy" in systems and through is not None:
    def file_list(source: str) -> str:
        return ", ".join(f"'{name}'" for name in daily_files(source))

    loaded["order_lines"] = run_sql(src_root / "legacy/load_order_lines.sql",
                                    {"{files}": file_list("order_lines")})
    loaded["shipments"] = run_sql(src_root / "legacy/load_shipments.sql", {
        "{files}": file_list("shipments"),
        "{freight_column}": {"v1": "freight_cost", "v2": "freight_cost_usd"}[loader]})

# COMMAND ----------

result = {
    "through": through.isoformat() if through else None,
    "systems": list(systems),
    "legacy_loader": loader if "legacy" in systems else None,
    "generator": {"seed": manifest["seed"], "version": manifest["generator_version"],
                  "checksums_match": True, "files": len(expected),
                  "python": platform.python_version()},
    "delivered": delivered,
    "legacy_loaded": loaded,
    "seconds": round(time.monotonic() - started, 1),
}
print(json.dumps(result, indent=2))
dbutils.notebook.exit(json.dumps(result))  # noqa: F821 - provided by Databricks
