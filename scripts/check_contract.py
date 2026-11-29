"""Enforces data contracts before a shared interface is published.

    uv run python scripts/check_contract.py compat --base origin/main

``compat`` compares every contract in ``contracts/`` with its version on the
base branch. A published contract is append-only: removing, renaming,
retyping, or loosening a column, or changing the grain or object, fails,
whatever the new file says. Deleting a published contract also fails. Draft
contracts may change freely.

The functions ``conformance`` and ``data_check_sql`` check a built candidate
view against its contract; the workspace gate uses them.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS = "contracts"
STATUSES = ("draft", "published", "deprecated")
REQUIRED = ("name", "version", "status", "owner", "object", "grain", "columns")


class ContractError(ValueError):
    """A contract file is malformed."""


def normalise_type(value: str) -> str:
    return re.sub(r"\s+", "", str(value)).lower()


def parse_contract(text: str) -> dict[str, Any]:
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise ContractError("A contract must be a mapping")
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ContractError(f"Missing keys: {missing}")
    if data["status"] not in STATUSES:
        raise ContractError(f"status must be one of {STATUSES}")
    if not data["columns"]:
        raise ContractError("A contract needs at least one column")
    names = []
    for column in data["columns"]:
        if not {"name", "type", "nullable"} <= set(column):
            raise ContractError(f"Column needs name, type, and nullable: {column}")
        column["type"] = normalise_type(column["type"])
        names.append(column["name"])
    if len(names) != len(set(names)):
        raise ContractError("Duplicate column names")
    unknown = [key for key in data["grain"] if key not in names]
    if unknown:
        raise ContractError(f"Grain columns not in the contract: {unknown}")
    return data


def compatibility(base: dict[str, Any], head: dict[str, Any]) -> list[str]:
    """Problems that make ``head`` an incompatible change to a published ``base``."""
    if base["status"] == "draft":
        return []
    problems = []
    for key in ("name", "object"):
        if head[key] != base[key]:
            problems.append(f"{key} changed from {base[key]} to {head[key]}")
    if list(head["grain"]) != list(base["grain"]):
        problems.append(f"grain changed from {base['grain']} to {head['grain']}")
    new_columns = {column["name"]: column for column in head["columns"]}
    for column in base["columns"]:
        name = column["name"]
        if name not in new_columns:
            problems.append(f"{name}: removed")
            continue
        new = new_columns[name]
        if new["type"] != column["type"]:
            problems.append(f"{name}: type changed from {column['type']} to {new['type']}")
        if new["nullable"] and not column["nullable"]:
            problems.append(f"{name}: changed from not nullable to nullable")
    return problems


def compare_contract_sets(base: dict[str, str], head: dict[str, str]) -> dict[str, list[str]]:
    """Problems per contract file between the base branch and the pull request."""
    problems: dict[str, list[str]] = {}
    for path, base_text in sorted(base.items()):
        old = parse_contract(base_text)
        if path not in head:
            if old["status"] != "draft":
                problems[path] = [f"published contract {old['name']} was removed"]
            continue
        found = compatibility(old, parse_contract(head[path]))
        if found:
            problems[path] = found
    for path, head_text in head.items():
        if path not in base:
            parse_contract(head_text)  # new contracts must at least be valid
    return problems


def conformance(contract: dict[str, Any], columns: list[tuple[str, str]]) -> list[str]:
    """Problems between a built view's (name, type) columns and its contract."""
    actual = {name: normalise_type(kind) for name, kind in columns}
    expected = {column["name"]: column["type"] for column in contract["columns"]}
    problems = [f"{name}: missing from the view" for name in expected if name not in actual]
    problems += [f"{name}: in the view but not in the contract"
                 for name in actual if name not in expected]
    problems += [f"{name}: view type {actual[name]}, contract {kind}"
                 for name, kind in expected.items() if name in actual and actual[name] != kind]
    return problems


def data_check_sql(contract: dict[str, Any], table: str) -> str:
    """One row: total rows, distinct grain keys, then a null count per non-nullable column."""
    grain = ", ".join(contract["grain"])
    nulls = [f"count_if({column['name']} IS NULL) AS null_{column['name']}"
             for column in contract["columns"] if not column["nullable"]]
    return (f"SELECT count(*) AS row_count, count(DISTINCT {grain}) AS distinct_keys, "
            + ", ".join(nulls) + f" FROM {table}")


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True,
                          cwd=ROOT).stdout


def contracts_at(ref: str) -> dict[str, str]:
    names = [n for n in _git("ls-tree", "-r", "--name-only", ref, CONTRACTS).splitlines()
             if n.endswith(".yaml")]
    return {name: _git("show", f"{ref}:{name}") for name in names}


def contracts_in_tree() -> dict[str, str]:
    return {path.relative_to(ROOT).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted((ROOT / CONTRACTS).rglob("*.yaml"))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    compat = commands.add_parser("compat", help="compare contracts with the base branch")
    compat.add_argument("--base", default="origin/main", help="git ref of the base branch")
    args = parser.parse_args()

    try:
        problems = compare_contract_sets(contracts_at(args.base), contracts_in_tree())
    except ContractError as error:
        sys.exit(f"Invalid contract: {error}")
    if not problems:
        print(f"Contracts are compatible with {args.base}.")
        return
    for path, found in problems.items():
        print(f"{path} breaks its published contract:")
        for problem in found:
            print(f"  - {problem}")
    print("A breaking change needs a new interface version alongside the published one.")
    sys.exit(1)


if __name__ == "__main__":
    main()
