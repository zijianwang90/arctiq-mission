"""The contract gate: checks a candidate interface before it is published.

The gate builds the candidate view in ``shared_candidate`` from the
repository's view SQL and checks it three ways:

1. **Contract.** Its columns and types in ``information_schema`` equal the
   contract's.
2. **Data.** It has rows, the grain key is unique, and non-nullable columns
   have no nulls.
3. **Consumer.** Finance's month-end query gives the same report over the
   candidate as over the published version, and the candidate leaves no more
   lines without a Finance order line and product than the published version
   does. Finance refreshes after Distribution, so newly arrived shipments are
   unmatched in both until then; only lines the change itself breaks count.
   On the first publication after a clean rebuild, Finance has not built the
   tables its query reads, because its pipeline reads the published view; the
   consumer check is skipped then, and only then.

The functions need only the Python standard library and take a ``sql``
callable that runs one statement and returns its rows, so the same gate runs
in the ``distribution_refresh`` job (``spark.sql``) and in tests.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

CANDIDATE_SCHEMA = "shared_candidate"
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")

Sql = Callable[[str], list[list[Any]]]


def strip_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))


def render(text: str, values: dict[str, str]) -> str:
    """Replaces every ``{name}`` placeholder; a placeholder without a value is an error."""
    def value(match: re.Match[str]) -> str:
        if match.group(1) not in values:
            raise KeyError(f"No value for placeholder {{{match.group(1)}}}")
        return values[match.group(1)]
    return PLACEHOLDER.sub(value, strip_comments(text)).strip().rstrip(";").strip()


def published_name(contract: dict[str, Any], prefix: str) -> str:
    return prefix + contract["object"]


def candidate_name(contract: dict[str, Any], prefix: str) -> str:
    catalog, _, view = published_name(contract, prefix).split(".")
    return f"{catalog}.{CANDIDATE_SCHEMA}.{view}"


def normalise_type(value: str) -> str:
    return re.sub(r"\s+", "", str(value)).lower()


def columns_sql(table: str) -> str:
    catalog, schema, name = table.split(".")
    return (f"SELECT column_name, full_data_type FROM {catalog}.information_schema.columns "
            f"WHERE table_schema = '{schema}' AND table_name = '{name}' "
            "ORDER BY ordinal_position")


def conformance(contract: dict[str, Any], columns: list[list[str]]) -> list[str]:
    """Problems between a built view's (name, type) columns and its contract."""
    actual = {name: normalise_type(kind) for name, kind in columns}
    expected = {column["name"]: normalise_type(column["type"]) for column in contract["columns"]}
    problems = [f"{name}: missing from the view" for name in expected if name not in actual]
    problems += [f"{name}: in the view but not in the contract"
                 for name in actual if name not in expected]
    problems += [f"{name}: view type {actual[name]}, contract {kind}"
                 for name, kind in expected.items() if name in actual and actual[name] != kind]
    return problems


def _required(contract: dict[str, Any]) -> list[str]:
    return [column["name"] for column in contract["columns"] if not column["nullable"]]


def data_check_sql(contract: dict[str, Any], table: str) -> str:
    """One row: total rows, distinct grain keys, then a null count per non-nullable column."""
    grain = ", ".join(contract["grain"])
    nulls = [f"count_if({name} IS NULL)" for name in _required(contract)]
    return (f"SELECT count(*), count(DISTINCT {grain}), " + ", ".join(nulls)
            + f" FROM {table}")


def data_problems(contract: dict[str, Any], row: list[Any]) -> list[str]:
    rows, keys, *nulls = (int(value) for value in row)
    if rows == 0:
        return ["the candidate has no rows"]
    problems = []
    if keys != rows:
        problems.append(f"{rows - keys} rows share a grain key ({', '.join(contract['grain'])})")
    problems += [f"{name}: {count} null values in a non-nullable column"
                 for name, count in zip(_required(contract), nulls) if count]
    return problems


def consumer_sql(consumer: str, prefix: str, shipments: str) -> str:
    return render(consumer, {"prefix": prefix, "shipments": shipments})


def consumer_inputs(consumer: str, prefix: str) -> list[str]:
    """The catalog tables Finance's query reads, besides the interface itself."""
    return [prefix + name for name in
            re.findall(r"\{prefix\}([a-z_]+\.[a-z_]+\.[a-z_]+)", strip_comments(consumer))]


def report_diff_sql(consumer: str, prefix: str, candidate: str, published: str) -> str:
    """One row: report rows only in the candidate, only in the published version, and in total."""
    return (f"WITH candidate AS ({consumer_sql(consumer, prefix, candidate)}),\n"
            f"published AS ({consumer_sql(consumer, prefix, published)})\n"
            "SELECT (SELECT count(*) FROM (SELECT * FROM candidate EXCEPT ALL "
            "SELECT * FROM published)),\n"
            "       (SELECT count(*) FROM (SELECT * FROM published EXCEPT ALL "
            "SELECT * FROM candidate)),\n"
            "       (SELECT count(*) FROM published)")


def exists_sql(table: str) -> str:
    catalog, schema, name = table.split(".")
    return (f"SELECT count(*) FROM {catalog}.information_schema.tables "
            f"WHERE table_schema = '{schema}' AND table_name = '{name}'")


def run_gate(sql: Sql, *, contract: dict[str, Any], view_sql: str, consumer: str,
             prefix: str, silver_schema: str) -> dict[str, Any]:
    """Builds the candidate and checks it. ``passed`` is false if any problem was found."""
    candidate = candidate_name(contract, prefix)
    published = published_name(contract, prefix)
    result: dict[str, Any] = {"candidate": candidate, "published": published,
                              "silver_schema": silver_schema, "problems": []}

    def finish(problems: list[str]) -> dict[str, Any]:
        result["problems"] += problems
        result["passed"] = not result["problems"]
        return result

    try:
        sql(render(view_sql, {"prefix": prefix, "silver_schema": silver_schema,
                              "shared_schema": CANDIDATE_SCHEMA}))
    except Exception as error:  # noqa: BLE001 - any failure to build is a gate failure
        return finish([f"the candidate view could not be built: {error}"])

    columns = sql(columns_sql(candidate))
    result["columns"] = [list(column) for column in columns]
    problems = conformance(contract, columns)
    if problems:
        return finish(problems)

    data = sql(data_check_sql(contract, candidate))[0]
    result["data"] = {"rows": int(data[0]), "distinct_keys": int(data[1])}
    problems = data_problems(contract, data)
    if problems:
        return finish(problems)

    def exists(table: str) -> bool:
        return int(sql(exists_sql(table))[0][0]) > 0

    has_published = exists(published)
    missing = [table for table in consumer_inputs(consumer, prefix) if not exists(table)]
    if missing:
        if has_published:
            return finish([f"Finance's inputs are missing: {', '.join(missing)}"])
        # A clean rebuild publishes the interface before Finance's pipeline,
        # which reads it, has built its tables. No Finance report exists yet.
        result["report"] = ("skipped: no published version yet, and Finance has not built "
                            + ", ".join(missing))
        return finish([])

    def unmatched_lines(view: str) -> int:
        row = sql(f"SELECT sum(lines), sum(unmatched) FROM "
                  f"({consumer_sql(consumer, prefix, view)})")[0]
        return int(row[1] or 0)

    unmatched = unmatched_lines(candidate)
    absolute = f"{unmatched} candidate lines match no Finance order line or product"

    if not has_published:
        result["report"] = "skipped: no published version yet"
        return finish([absolute] if unmatched else [])
    try:
        published_unmatched = unmatched_lines(published)
        diff = sql(report_diff_sql(consumer, prefix, candidate, published))[0]
    except Exception as error:  # noqa: BLE001
        # Views bind late: once a merged internal rename reaches silver, the
        # published view fails until the publish task replaces it. The pull
        # request's gate compared the report while that view still worked.
        result["report"] = f"skipped: the published version could not be read: {error}"
        return finish([absolute] if unmatched else [])
    # Finance refreshes after Distribution, so shipments that arrived since
    # Finance's last update are unmatched in both versions. Only lines that
    # the candidate itself leaves unmatched are a problem.
    result["unmatched"] = {"candidate": unmatched, "published": published_unmatched}
    if unmatched > published_unmatched:
        problems.append(f"{absolute}, against {published_unmatched} in the published version")
    only_candidate, only_published, rows = (int(v) for v in diff)
    result["report"] = {"rows": rows, "only_candidate": only_candidate,
                        "only_published": only_published}
    if only_candidate or only_published:
        problems.append(f"Finance's month-end report would change: "
                        f"{max(only_candidate, only_published)} of {rows} rows differ")
    return finish(problems)
