"""Asks Finance's Genie space every evaluation question and checks the answers.

    uv run python scripts/run_ai_eval.py --profile arctiq-free [--repeat 2]

Each question starts a new conversation through the Genie Conversation API, so
answers do not depend on earlier questions. The script records Genie's SQL,
its text answer, and the result table, and checks the table against the
expected answer in tests/ai_eval/questions.yaml. Every result is kept,
including failures; questions are never reworded to make Genie pass.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from typing import Any

from ai_eval import check_answer, load_questions
from genie_space import VARIANTS, load_space, ours, variant
from workspace import ROOT, Workspace, add_common_arguments, write_evidence

DONE = ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED")


def answer_parts(message: dict[str, Any]) -> dict[str, Any]:
    """Genie's SQL, text answer, and query attachment id from a finished message."""
    parts: dict[str, Any] = {"status": message.get("status"), "sql": None, "text": None,
                             "attachment_id": None}
    for attachment in message.get("attachments") or []:
        if "query" in attachment and parts["sql"] is None:
            parts["sql"] = attachment["query"].get("query")
            parts["attachment_id"] = attachment.get("attachment_id")
        elif "text" in attachment and parts["text"] is None:
            parts["text"] = attachment["text"].get("content")
    if message.get("error"):
        parts["error"] = message["error"].get("error") or str(message["error"])
    return parts


def result_table(response: dict[str, Any]) -> dict[str, Any]:
    statement = response.get("statement_response", {})
    columns = [c["name"] for c in statement.get("manifest", {}).get("schema", {})
               .get("columns", [])]
    return {"columns": columns, "rows": statement.get("result", {}).get("data_array") or []}


def ask(ws: Workspace, space_id: str, question: str) -> dict[str, Any]:
    base = f"/api/2.0/genie/spaces/{space_id}"
    started = ws.cli_json(["api", "post", f"{base}/start-conversation",
                           "--json", json.dumps({"content": question})])
    path = f"{base}/conversations/{started['conversation_id']}/messages/{started['message_id']}"
    message = started.get("message", {})
    deadline = time.monotonic() + 300
    while message.get("status") not in DONE and time.monotonic() < deadline:
        time.sleep(3)
        message = ws.cli_json(["api", "get", path])
    parts = answer_parts(message)
    parts["conversation_id"] = started["conversation_id"]
    parts["result"] = None
    if parts["attachment_id"]:
        parts["result"] = result_table(ws.cli_json(
            ["api", "get", f"{path}/attachments/{parts['attachment_id']}/query-result"]))
    return parts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    add_common_arguments(parser)
    parser.add_argument("--repeat", type=int, default=1, help="ask every question this many times")
    parser.add_argument("--only", help="ask only the question with this id")
    parser.add_argument("--variant", choices=VARIANTS, default="main",
                        help="control asks the space without instructions")
    args = parser.parse_args()

    ws = Workspace.connect(args)
    title = variant(load_space(), args.variant)["title"]
    spaces = ours(ws.cli_json(["api", "get", "/api/2.0/genie/spaces?page_size=100"])
                  .get("spaces", []), title)
    if not spaces:
        sys.exit(f"No Genie space titled {title!r}; run scripts/genie_space.py first.")
    space_id = spaces[0]["space_id"]

    results = []
    for question in load_questions():
        if args.only and question["id"] != args.only:
            continue
        for attempt in range(1, args.repeat + 1):
            answer = ask(ws, space_id, question["question"])
            outcome = check_answer(question["expected"], answer["result"],
                                   tolerance=question["tolerance"],
                                   percent=question.get("percent", False))
            results.append({"id": question["id"], "attempt": attempt,
                            "question": question["question"],
                            "expected": json.loads(json.dumps(question["expected"], default=str)),
                            **outcome, **{k: v for k, v in answer.items()
                                          if k != "attachment_id"}})
            mark = "PASS" if outcome["passed"] else "FAIL"
            print(f"{mark} {question['id']} #{attempt}"
                  + ("" if outcome["passed"] else f": {outcome['reason']}"))
    passed = sum(r["passed"] for r in results)
    print(f"{passed} of {len(results)} answers match the reference")
    name = "ai-eval" + ("" if args.variant == "main" else f"-{args.variant}") \
        + (f"-{args.only}" if args.only else "")
    path = write_evidence(name, ws, {"space_id": space_id, "variant": args.variant, "passed": passed,
                                     "asked": len(results), "results": results})
    print(f"Evidence: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
