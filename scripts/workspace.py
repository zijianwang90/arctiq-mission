"""Helpers for scripts that act on the Databricks workspace.

Everything goes through the Databricks CLI, so the scripts use whatever
authentication the CLI has: a local profile (``--profile``) or the
``DATABRICKS_*`` environment variables in GitHub Actions. The scripts need only
the Python standard library.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
GENERATED = ROOT / "data" / "generated"
LEGACY_DIR = ROOT / "src" / "legacy"
EVIDENCE = ROOT / "evidence"


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--target", default="dev", help="bundle target (default: dev)")
    parser.add_argument("--profile", help="Databricks CLI profile; omit to use environment variables")


@dataclass
class Workspace:
    target: str
    profile: str | None
    prefix: str = ""
    warehouse_id: str = ""
    log: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def connect(cls, args: argparse.Namespace) -> Workspace:
        workspace = cls(args.target, args.profile)
        bundle = workspace.cli_json(["bundle", "validate", "--target", args.target])
        workspace.prefix = bundle["variables"]["catalog_prefix"]["value"]
        warehouses = workspace.cli_json(["warehouses", "list"])
        if not warehouses:
            sys.exit("No SQL warehouse is available to this identity.")
        workspace.warehouse_id = warehouses[0]["id"]
        return workspace

    def _cli(self, args: list[str], *, json_output: bool) -> str:
        command = ["databricks", *args]
        if self.profile:
            command += ["--profile", self.profile]
        if json_output:
            command += ["--output", "json"]
        result = subprocess.run(command, capture_output=True, text=True, cwd=ROOT)
        if result.returncode != 0:
            raise RuntimeError(f"{' '.join(command)} failed:\n{result.stderr.strip()}")
        return result.stdout

    def cli(self, args: list[str]) -> str:
        return self._cli(args, json_output=False)

    def cli_json(self, args: list[str]) -> Any:
        return json.loads(self._cli(args, json_output=True))

    def render(self, sql: str) -> str:
        return sql.replace("{prefix}", self.prefix)

    def sql(self, statement: str) -> list[list[Any]]:
        """Runs one statement on the SQL warehouse and returns its rows."""
        statement = self.render(statement).strip().rstrip(";")
        body = {"warehouse_id": self.warehouse_id, "statement": statement,
                "wait_timeout": "50s", "on_wait_timeout": "CONTINUE"}
        response = self.cli_json(["api", "post", "/api/2.0/sql/statements",
                                  "--json", json.dumps(body)])
        while response["status"]["state"] in ("PENDING", "RUNNING"):
            time.sleep(2)
            response = self.cli_json(["api", "get",
                                      f"/api/2.0/sql/statements/{response['statement_id']}"])
        state = response["status"]["state"]
        first_line = " ".join(statement.split())[:100]
        self.log.append({"statement": first_line, "state": state})
        if state != "SUCCEEDED":
            message = response["status"].get("error", {}).get("message", state)
            raise RuntimeError(f"SQL failed: {first_line}\n{message}")
        rows = response.get("result", {}).get("data_array") or []
        chunk = response.get("result", {}).get("next_chunk_internal_link")
        while chunk:
            page = self.cli_json(["api", "get", chunk])
            rows += page.get("data_array") or []
            chunk = page.get("next_chunk_internal_link")
        return rows

    def sql_file(self, path: Path) -> None:
        for statement in split_statements(path.read_text(encoding="utf-8")):
            self.sql(statement)

    def list_files(self, volume_dir: str) -> set[str]:
        """Names of the files in a volume directory, or an empty set if it does not exist."""
        try:
            entries = self.cli_json(["fs", "ls", f"dbfs:{volume_dir}"])
        except RuntimeError as error:
            if "no such directory" in str(error).lower() or "not found" in str(error).lower():
                return set()
            raise
        return {entry["name"].rstrip("/").rsplit("/", 1)[-1] for entry in entries}

    def mkdir(self, volume_dir: str) -> None:
        self.cli(["fs", "mkdir", f"dbfs:{volume_dir}"])

    def upload(self, local: Path, volume_path: str) -> None:
        self.mkdir(volume_path.rsplit("/", 1)[0])
        self.cli(["fs", "cp", str(local), f"dbfs:{volume_path}", "--overwrite"])

    def upload_missing(self, local_dir: Path, volume_dir: str, names: list[str]) -> list[str]:
        """Uploads the named files from local_dir that the volume directory lacks."""
        self.mkdir(volume_dir)
        missing = sorted(set(names) - self.list_files(volume_dir))
        if missing:
            staging = EVIDENCE / ".staging"
            if staging.exists():
                for old in staging.iterdir():
                    old.unlink()
            staging.mkdir(parents=True, exist_ok=True)
            for name in missing:
                (staging / name).write_bytes((local_dir / name).read_bytes())
            self.cli(["fs", "cp", "--recursive", "--concurrency", "16", str(staging),
                      f"dbfs:{volume_dir}"])
            for name in missing:
                (staging / name).unlink()
        return missing


def split_statements(text: str) -> list[str]:
    """Splits a SQL file on semicolons at line ends, ignoring ``--`` comment lines."""
    lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    statements, current = [], []
    for line in lines:
        current.append(line)
        if line.rstrip().endswith(";"):
            statements.append("\n".join(current))
            current = []
    if "".join(current).strip():
        statements.append("\n".join(current))
    return [s for s in statements if s.strip()]


def git_commit() -> str:
    result = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True, cwd=ROOT)
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                           cwd=ROOT).stdout.strip()
    return result.stdout.strip() + ("-dirty" if dirty else "")


def write_evidence(name: str, workspace: Workspace, result: dict[str, Any]) -> Path:
    """Writes a machine-readable result for the presentation page."""
    folder = EVIDENCE / workspace.target
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.json"
    record = {
        "step": name,
        "finished_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": git_commit(),
        "target": workspace.target,
        "catalog_prefix": workspace.prefix,
        **result,
        "statements": workspace.log,
    }
    path.write_text(json.dumps(record, indent=2, default=str) + "\n", encoding="utf-8")
    return path
