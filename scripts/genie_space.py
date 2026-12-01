"""Creates or updates Finance's Genie space from src/finance/genie/space.yaml.

    uv run python scripts/genie_space.py --profile arctiq-free          # dev target

The space is found by title, so a repeat run updates the same space instead of
creating another. ``--variant control`` builds a second space over the same
tables with no instructions, examples, or sample questions, to measure what
the guidance contributes to the evaluation. The space list can lag a new space by a few seconds, and
Genie gives a second space with the same title a timestamp suffix; the script
keeps the oldest such space and trashes the copies. Its tables, instructions, trusted example queries, and sample
questions all come from the file; nothing is edited in the Genie UI.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from typing import Any

import yaml

from workspace import ROOT, Workspace, add_common_arguments, write_evidence

SPACE = ROOT / "src" / "finance" / "genie" / "space.yaml"


def load_space() -> dict[str, Any]:
    return yaml.safe_load(SPACE.read_text(encoding="utf-8"))


VARIANTS = ("main", "control")


def variant(space: dict[str, Any], name: str) -> dict[str, Any]:
    """The space definition for a variant; the control keeps only the tables."""
    if name == "main":
        return space
    if name != "control":
        raise ValueError(f"Unknown variant {name}")
    return {**space, "title": f"{space['title']} (control, no instructions)",
            "description": "Control for the Genie evaluation: the same tables with no "
                           "instructions, example queries, or sample questions.",
            "instructions": "", "example_queries": [], "sample_questions": [],
            "permissions": {}}


def _id(*parts: str) -> str:
    return hashlib.md5("\0".join(parts).encode()).hexdigest()


def _lines(text: str) -> list[str]:
    return text.strip().splitlines(keepends=True)


def serialized_space(space: dict[str, Any], prefix: str) -> dict[str, Any]:
    """The Genie API's serialized_space for a bundle target's catalog prefix."""
    def render(text: str) -> str:
        return text.replace("{prefix}", prefix)

    samples = [{"id": _id("sample", q), "question": [q]} for q in space["sample_questions"]]
    examples = [{"id": _id("example", q["question"]), "question": [q["question"]],
                 "sql": _lines(render(q["sql"]))} for q in space["example_queries"]]
    serialized: dict[str, Any] = {
        "version": 2,
        "config": {"sample_questions": sorted(samples, key=lambda q: q["id"])},
        "data_sources": {"tables": [{"identifier": render(t)} for t in sorted(space["tables"])]},
    }
    if space["instructions"].strip() or examples:
        serialized["instructions"] = {
            "text_instructions": [{"id": _id("instructions"),
                                   "content": _lines(space["instructions"])}],
            "example_question_sqls": sorted(examples, key=lambda q: q["id"]),
        }
    return serialized


def space_acl(space: dict[str, Any]) -> dict[str, Any]:
    return {"access_control_list": [{"group_name": group, "permission_level": level}
                                    for group, level in sorted(space.get("permissions", {})
                                                               .items())]}


def ours(spaces: list[dict[str, Any]], title: str) -> list[dict[str, Any]]:
    """Spaces with this title or a timestamped copy of it, oldest first."""
    return sorted((s for s in spaces if s.get("title") == title
                   or s.get("title", "").startswith(title + " 20")),
                  key=lambda s: s.get("create_time", ""))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--variant", choices=VARIANTS, default="main")
    args = parser.parse_args()

    ws = Workspace.connect(args)
    space = variant(load_space(), args.variant)
    body = {"title": space["title"], "description": space["description"].strip(),
            "warehouse_id": ws.warehouse_id,
            "serialized_space": json.dumps(serialized_space(space, ws.prefix))}
    existing = ours(ws.cli_json(["api", "get", "/api/2.0/genie/spaces?page_size=100"])
                    .get("spaces", []), space["title"])
    for copy in existing[1:]:
        ws.cli(["genie", "trash-space", copy["space_id"]])
        print(f"Trashed duplicate space {copy['title']} ({copy['space_id']})")
    if existing:
        space_id = existing[0]["space_id"]
        ws.cli_json(["api", "patch", f"/api/2.0/genie/spaces/{space_id}",
                     "--json", json.dumps(body)])
        action = "updated"
    else:
        space_id = ws.cli_json(["api", "post", "/api/2.0/genie/spaces",
                                "--json", json.dumps(body)])["space_id"]
        action = "created"
        time.sleep(10)  # let the list catch up before the next run looks
    print(f"Genie space {action}: {space['title']} ({space_id})")
    if space.get("permissions"):
        ws.cli_json(["permissions", "update", "genie", space_id, "--json",
                     json.dumps(space_acl(space))])
        print(f"Granted {space['permissions']} on the space")
    name = "genie-space" if args.variant == "main" else f"genie-space-{args.variant}"
    path = write_evidence(name, ws, {"space_id": space_id, "action": action,
                                              "title": space["title"],
                                              "tables": serialized_space(space, ws.prefix)
                                              ["data_sources"]["tables"]})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
