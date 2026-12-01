"""The access model behind the permissions diagram.

It is src/platform/grants.yaml, the file the grant reconciler applies,
flattened into a list of principals and a list of catalogs and schemas. The
diagram is drawn from it, so it shows the permissions that are deployed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

GRANTS = Path(__file__).resolve().parents[2] / "src" / "platform" / "grants.yaml"


def access_model(path: Path = GRANTS) -> dict[str, Any]:
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    principals = [{"key": key, "kind": "service_principal" if "service_principal" in value
                   else "group", "name": value.get("service_principal") or value["group"]}
                  for key, value in spec["principals"].items()]
    objects = []
    for catalog, config in spec["catalogs"].items():
        objects.append({"catalog": catalog, "schema": None, "owner": config["owner"],
                        "grants": config.get("grants", {})})
        for schema, schema_config in config.get("schemas", {}).items():
            objects.append({"catalog": catalog, "schema": schema,
                            "owner": schema_config["owner"],
                            "grants": schema_config.get("grants", {})})
    return {"principals": principals, "objects": objects}
