# Databricks notebook source
# Runs a version-controlled SQL file with the target's catalog prefix and
# schema names. Used by publish tasks so the statements live in the
# repository, not in a job. `placeholders` is a JSON object of further
# {name} values, for example the schemas a view reads and writes.

# COMMAND ----------

import json
import re
from pathlib import Path

sql_file = Path(dbutils.widgets.get("sql_file"))  # noqa: F821 - provided by Databricks
values = {"prefix": dbutils.widgets.get("catalog_prefix"),  # noqa: F821
          **json.loads(dbutils.widgets.get("placeholders") or "{}")}  # noqa: F821

text = "\n".join(line for line in sql_file.read_text(encoding="utf-8").splitlines()
                 if not line.strip().startswith("--"))
text = re.sub(r"\{([a-z_]+)\}", lambda match: values[match.group(1)], text)
statements = [s.strip() for s in text.split(";") if s.strip()]
for statement in statements:
    spark.sql(statement)  # noqa: F821

dbutils.notebook.exit(json.dumps({"sql_file": sql_file.name, "statements": len(statements)}))  # noqa: F821
