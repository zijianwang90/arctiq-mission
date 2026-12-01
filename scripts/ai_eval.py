"""Reference answers and answer checking for the Genie evaluation set.

The evaluation set, ``tests/ai_eval/questions.yaml``, pairs each English
question with a ``reference`` specification. ``reference_answer`` computes the
answer from the generator's ground truth with the business rules in
``generator.reference``; it shares no code or SQL with Genie or the pipelines.

    uv run python scripts/ai_eval.py --write   # refresh the expected answers

``check_answer`` compares the table Genie's query returned with the expected
answer. A specification has a ``measure``, an optional ``filter`` on month
(``2025-03``), quarter (``2025-Q2``), or any dimension, an optional ``by``
dimension, and an optional ``pick`` of ``top`` or ``bottom``.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml

from generator.rng import Rng
from generator.settings import load_settings
from generator.truth import build_truth

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "tests" / "ai_eval" / "questions.yaml"
DIMENSIONS = ("month", "quarter", "region", "category", "segment", "customer_name")
AMOUNTS = ("revenue", "cogs", "freight", "gross_margin")
RATIOS = {"margin_pct": "gross_margin", "freight_pct": "freight"}
CENT = Decimal("0.01")
BASIS = Decimal("0.0001")


def margin_lines() -> list[dict[str, Any]]:
    """One row per shipment line with its dimensions and amounts in cents."""
    settings = load_settings()
    truth = build_truth(settings, Rng(settings.seed, "truth"))
    order_lines = {line.order_line_id: line for line in truth.order_lines}
    products = {product.sku: product for product in truth.products}
    customers = {customer.customer_id: customer for customer in truth.customers}
    regions = {warehouse.warehouse_id: warehouse.region for warehouse in truth.warehouses}
    lines = []
    for shipment in truth.shipments:
        order = order_lines[shipment.order_line_id]
        product = products[order.sku]
        customer = customers[order.customer_id]
        revenue = shipment.qty_shipped * order.unit_price_cents
        cogs = shipment.qty_shipped * product.standard_cost_cents
        month = shipment.ship_date.strftime("%Y-%m")
        lines.append({
            "month": month,
            "quarter": f"{shipment.ship_date.year}-Q{(shipment.ship_date.month - 1) // 3 + 1}",
            "region": regions[shipment.warehouse_id],
            "category": product.category,
            "segment": customer.segment,
            "customer_name": customer.customer_name,
            "revenue": revenue, "cogs": cogs, "freight": shipment.freight_cents,
            "gross_margin": revenue - cogs - shipment.freight_cents,
        })
    return lines


def _measure(lines: list[dict[str, Any]], measure: str) -> Decimal:
    if measure in AMOUNTS:
        return (Decimal(sum(line[measure] for line in lines)) / 100).quantize(CENT)
    numerator = sum(line[RATIOS[measure]] for line in lines)
    return (Decimal(numerator) / Decimal(sum(line["revenue"] for line in lines))).quantize(BASIS)


def reference_answer(lines: list[dict[str, Any]], spec: dict[str, Any]) -> dict[str, Any]:
    measure, by = spec["measure"], spec.get("by")
    if measure not in AMOUNTS and measure not in RATIOS:
        raise ValueError(f"Unknown measure {measure}")
    for name in [by, *spec.get("filter", {})]:
        if name is not None and name not in DIMENSIONS:
            raise ValueError(f"Unknown dimension {name}")
    selected = [line for line in lines
                if all(line[name] == value for name, value in spec.get("filter", {}).items())]
    if by is None:
        return {"value": _measure(selected, measure)}
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in selected:
        groups[line[by]].append(line)
    rows = {label: _measure(group, measure) for label, group in sorted(groups.items())}
    if spec.get("pick") is None:
        return {"rows": rows}
    choose = max if spec["pick"] == "top" else min
    label = choose(rows, key=rows.get)
    return {"answer": label, "value": rows[label]}


# Checking ----------------------------------------------------------------------

def _number(cell: Any) -> Decimal | None:
    try:
        return Decimal(str(cell).replace(",", "").replace("$", "").rstrip("%"))
    except (InvalidOperation, ValueError):
        return None


def _matches(cell: Any, expected: Decimal, tolerance: Decimal, percent: bool) -> bool:
    number = _number(cell)
    if number is None:
        return False
    if abs(number - expected) <= tolerance:
        return True
    # A ratio may also be shown as a percentage (38.12 for 0.3812).
    return percent and abs(number - expected * 100) <= tolerance * 100


def _row_has(row: list[Any], label: str, value: Decimal, tolerance: Decimal,
             percent: bool) -> bool:
    return (any(str(cell).strip() == label for cell in row)
            and any(_matches(cell, value, tolerance, percent) for cell in row))


def check_answer(expected: dict[str, Any], result: dict[str, Any] | None, *,
                 tolerance: str, percent: bool = False) -> dict[str, Any]:
    """Whether Genie's result table contains the expected answer, and why not."""
    if not result or not result.get("rows"):
        return {"passed": False, "reason": "Genie returned no query result"}
    rows, limit = result["rows"], Decimal(tolerance)
    if "answer" in expected:
        if _row_has(rows[0], expected["answer"], expected["value"], limit, percent):
            return {"passed": True}
        return {"passed": False,
                "reason": f"the first row is not {expected['answer']} with its value"}
    if "rows" in expected:
        for label, value in expected["rows"].items():
            if not any(_row_has(row, label, value, limit, percent) for row in rows):
                return {"passed": False, "reason": f"{label}: no row with this label and value"}
        return {"passed": True}
    if any(_matches(cell, expected["value"], limit, percent) for row in rows for cell in row):
        return {"passed": True}
    return {"passed": False, "reason": f"no cell equals {expected['value']}"}


# The question file -----------------------------------------------------------------

def _decimals(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _decimals(item) if key != "answer" else item for key, item in value.items()}
    return Decimal(str(value))


def load_questions(path: Path = QUESTIONS) -> list[dict[str, Any]]:
    questions = yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]
    for question in questions:
        question["expected"] = _decimals(question.get("expected", {}))
    return questions


def _strings(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _strings(item) for key, item in value.items()}
    return str(value)


def write_expected(path: Path = QUESTIONS) -> None:
    """Rewrites only the expected answers, keeping the rest of the file as written."""
    lines = margin_lines()
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    for question in data["questions"]:
        question["expected"] = _strings(reference_answer(lines, question["reference"]))
    header = []
    for line in path.read_text(encoding="utf-8").splitlines(True):
        if line.strip() and not line.startswith("#"):
            break
        header.append(line)
    body = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
    path.write_text("".join(header) + body, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true",
                        help="recompute the expected answers in questions.yaml")
    args = parser.parse_args()
    lines = margin_lines()
    for question in load_questions():
        answer = reference_answer(lines, question["reference"])
        print(f"{question['id']}: {answer}")
    if args.write:
        write_expected()
        print(f"Updated {QUESTIONS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
