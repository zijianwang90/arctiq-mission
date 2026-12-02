"""The Genie evaluation results the questions act shows."""

from __future__ import annotations

import json
from pathlib import Path

from presentation.genie import genie_results


def attempt(qid, number, passed, text="answer"):
    return {"id": qid, "attempt": number, "question": f"{qid}?", "expected": {"value": "1.00"},
            "passed": passed, "status": "COMPLETED", "sql": "SELECT 1", "text": text,
            "conversation_id": "secret-conversation", "result": {"columns": [], "rows": []}}


def write(folder: Path, name: str, results: list[dict]) -> None:
    passed = sum(r["passed"] for r in results)
    (folder / name).write_text(json.dumps({
        "finished_at": "2026-11-30T10:00:00Z", "commit": "abc1234", "target": "dev",
        "space_id": "secret-space", "passed": passed, "asked": len(results),
        "results": results}))


def test_attempts_are_grouped_by_question_in_order(tmp_path):
    write(tmp_path, "ai-eval.json", [attempt("a", 1, True), attempt("a", 2, True),
                                     attempt("b", 1, True), attempt("b", 2, False)])
    main = genie_results(tmp_path)["main"]
    assert (main["passed"], main["asked"]) == (3, 4)
    assert [q["id"] for q in main["questions"]] == ["a", "b"]
    assert [a["passed"] for a in main["questions"][1]["attempts"]] == [True, False]
    assert main["questions"][0]["expected"] == {"value": "1.00"}


def test_identifiers_of_the_workspace_are_left_out(tmp_path):
    write(tmp_path, "ai-eval.json", [attempt("a", 1, True)])
    text = json.dumps(genie_results(tmp_path))
    assert "secret" not in text


def test_the_control_run_is_included_when_recorded(tmp_path):
    write(tmp_path, "ai-eval.json", [attempt("a", 1, True)])
    write(tmp_path, "ai-eval-control.json", [attempt("a", 1, False, "Answer is $0.00")])
    control = genie_results(tmp_path)["control"]
    assert control["passed"] == 0
    assert control["questions"][0]["attempts"][0]["text"] == "Answer is $0.00"


def test_missing_results_are_none(tmp_path):
    assert genie_results(tmp_path) == {"main": None, "control": None}
