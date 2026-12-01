"""Finance's Genie space is built from a version-controlled definition."""

from __future__ import annotations

import json

from genie_space import load_space, ours, serialized_space


def test_space_reads_only_finance_gold_tables():
    space = serialized_space(load_space(), "dev_")
    tables = [t["identifier"] for t in space["data_sources"]["tables"]]
    assert tables == ["dev_kestrel_finance.gold.month_end_margin",
                      "dev_kestrel_finance.gold.shipment_margin_lines"]


def test_example_queries_use_the_target_catalog():
    space = serialized_space(load_space(), "")
    sql = "".join(space["instructions"]["example_question_sqls"][0]["sql"])
    assert "FROM kestrel_finance.gold.month_end_margin" in sql
    assert "{prefix}" not in json.dumps(space)


def test_instructions_define_margin_percentage_as_a_ratio_of_sums():
    space = serialized_space(load_space(), "")
    text = "".join(space["instructions"]["text_instructions"][0]["content"])
    assert "SUM(gross_margin) / SUM(revenue)" in text
    assert "Never average margin_pct" in text


def test_ids_are_stable_and_unique():
    first = serialized_space(load_space(), "")
    second = serialized_space(load_space(), "")
    assert first == second
    ids = [q["id"] for q in first["config"]["sample_questions"]]
    ids += [q["id"] for q in first["instructions"]["example_question_sqls"]]
    assert len(ids) == len(set(ids)) and all(len(i) == 32 for i in ids)


def test_no_evaluation_question_is_a_trusted_example():
    from ai_eval import load_questions

    asked = {q["question"].lower() for q in load_questions()}
    space = load_space()
    examples = {q["question"].lower() for q in space["example_queries"]}
    examples |= {q.lower() for q in space["sample_questions"]}
    assert not asked & examples


def test_timestamped_copies_are_found_and_the_oldest_is_kept():
    title = "Kestrel Finance - Month-end margin"
    spaces = [{"title": f"{title} 2026-12-01 02:07:30", "create_time": "2026-12-01T02:07:30Z"},
              {"title": "Bakehouse Sales Starter Space", "create_time": "2026-11-27T00:00:00Z"},
              {"title": title, "create_time": "2026-12-01T02:07:23Z"}]
    assert [s["title"] for s in ours(spaces, title)] == [title, f"{title} 2026-12-01 02:07:30"]


def test_the_control_space_has_the_same_tables_and_no_guidance():
    from genie_space import variant

    space = variant(load_space(), "control")
    assert space["title"] == "Kestrel Finance - Month-end margin (control, no instructions)"
    serialized = serialized_space(space, "dev_")
    assert serialized["data_sources"] == serialized_space(load_space(), "dev_")["data_sources"]
    assert "instructions" not in serialized
    assert serialized["config"]["sample_questions"] == []


def test_the_control_title_is_not_a_copy_of_the_main_space():
    from genie_space import variant

    main = load_space()["title"]
    assert ours([{"title": variant(load_space(), "control")["title"]}], main) == []


def test_finance_analysts_may_run_the_space_and_the_control_grants_nothing():
    from genie_space import space_acl, variant

    assert space_acl(load_space()) == {"access_control_list": [
        {"group_name": "finance_analysts", "permission_level": "CAN_RUN"}]}
    assert space_acl(variant(load_space(), "control")) == {"access_control_list": []}
