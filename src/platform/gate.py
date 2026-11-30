# Databricks notebook source
# The contract gate task in distribution_refresh: runs after the Distribution
# pipeline and before the publish task. It builds the candidate interface in
# shared_candidate from the silver schema the pipeline wrote, then checks it
# against its contract and Finance's month-end query (src/platform/contract_gate.py).
# A failure fails the task, so the publish task does not run and the published
# view, and the Finance report, keep serving the last version that passed.

# COMMAND ----------

import json
import sys
from pathlib import Path

import yaml


def param(name: str) -> str:
    return dbutils.widgets.get(name).strip()  # noqa: F821 - provided by Databricks


repo = Path(param("repo_root"))
sys.path.insert(0, str(repo / "src" / "platform"))
from contract_gate import run_gate  # noqa: E402


def sql(statement: str) -> list[list]:
    return [list(row) for row in spark.sql(statement).collect()]  # noqa: F821


result = run_gate(
    sql,
    contract=yaml.safe_load((repo / "contracts/distribution/shipments_v1.yaml").read_text()),
    view_sql=(repo / "src/distribution/shared/shipments_v1.sql").read_text(),
    consumer=(repo / "src/finance/consumer/month_end_margin.sql").read_text(),
    prefix=param("catalog_prefix"),
    silver_schema=param("silver_schema"),
)
print(json.dumps(result, indent=2, default=str))

# COMMAND ----------

if not result["passed"]:
    raise RuntimeError("Contract gate failed; shipments_v1 was not published:\n"
                       + "\n".join(f"- {problem}" for problem in result["problems"]))
dbutils.notebook.exit(json.dumps(result, default=str))  # noqa: F821
