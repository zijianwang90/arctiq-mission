"""Reading the gate task's result from `databricks bundle run` output."""

from run_gate import failure_message, gate_result

OUTPUT = """Output:
=======
Task contract_gate:
{"passed": true, "problems": [], "report": {"rows": 352}}
=======
Task publish:
{"sql_file": "shipments_v1.sql", "statements": 1}
"""


def test_gate_result_is_the_contract_gate_task_output():
    assert gate_result(OUTPUT) == {"passed": True, "problems": [], "report": {"rows": 352}}


def test_no_gate_output_gives_none():
    assert gate_result("Task publish:\n{}\n") is None


def test_failure_message_keeps_the_gate_problems():
    error = ("databricks bundle run failed:\nError: failed to reach TERMINATED or SKIPPED\n"
             "RuntimeError: Contract gate failed; shipments_v1 was not published:\n"
             "- freight_cost: missing from the view\n")
    assert failure_message(error).startswith("Contract gate failed")
    assert "freight_cost: missing from the view" in failure_message(error)
