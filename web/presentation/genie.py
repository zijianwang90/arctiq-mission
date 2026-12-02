"""The Genie evaluation results, from the evidence ``scripts/run_ai_eval.py`` writes.

``ai-eval.json`` is the space with instructions and trusted queries;
``ai-eval-control.json`` is the same tables with no guidance. Space and
conversation ids are left out: they identify the workspace and are of no use
to a reader of the page.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _summary(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    record = json.loads(path.read_text(encoding="utf-8"))
    questions: dict[str, dict[str, Any]] = {}
    for result in record["results"]:
        question = questions.setdefault(result["id"], {
            "id": result["id"], "question": result["question"],
            "expected": result["expected"], "attempts": []})
        question["attempts"].append({"passed": result["passed"], "text": result.get("text"),
                                     "sql": result.get("sql")})
    return {"passed": record["passed"], "asked": record["asked"],
            "finished_at": record.get("finished_at"), "commit": record.get("commit"),
            "target": record.get("target"), "questions": list(questions.values())}


def genie_results(folder: Path) -> dict[str, Any]:
    return {"main": _summary(folder / "ai-eval.json"),
            "control": _summary(folder / "ai-eval-control.json")}
