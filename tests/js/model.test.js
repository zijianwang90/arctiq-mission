import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

import { MODEL } from "../../web/static/js/model.js";
import { buildFrames } from "../../web/static/js/story.js";

const read = (path) => fs.readFileSync(new URL(`../../${path}`, import.meta.url), "utf8");
const table = (name) => MODEL.tables.find((t) => t.name === name);
const columnNames = (t) => t.columns.map((c) => c.name);

// Column names from a contract's columns list, in order.
function contractColumns(path) {
  const text = read(path);
  return [...text.split(/^columns:/m)[1].matchAll(/^\s+- name: (\w+)/gm)].map((m) => m[1]);
}

// Column names a CREATE ... AS SELECT returns: the alias, or the bare column.
function selectColumns(sql, object) {
  const body = sql.split(new RegExp(`(VIEW|TABLE) \\S*${object}\\b`))[2].split(/\nFROM /)[0];
  const select = body.slice(body.indexOf("AS SELECT") + "AS SELECT".length);
  return select.split(/,\s*\n/).map((expr) => expr.trim().split(/\s+/).at(-1).replace(/^\w+\./, ""));
}

test("the published view on the slide has the contract's columns and grain", () => {
  const view = table("distribution.shared.shipments_v1");
  assert.deepEqual(columnNames(view), contractColumns("contracts/distribution/shipments_v1.yaml"));
  assert.match(read("contracts/distribution/shipments_v1.yaml"), new RegExp(`grain: \\[${view.grain}\\]`));
});

test("the gold tables on the slide have the columns the Finance pipeline builds", () => {
  const sql = read("src/finance/pipeline/margin.sql");
  for (const name of ["shipment_margin_lines", "month_end_margin"]) {
    const shown = columnNames(table(`finance.gold.${name}`));
    const built = selectColumns(sql, `gold.${name}`);
    assert.deepEqual(shown.filter((c) => !built.includes(c)), [], name);
  }
});

test("every join on the slide connects columns that exist on both sides", () => {
  for (const join of MODEL.joins) {
    for (const side of [join.from, join.to]) {
      const t = table(side.table);
      assert.ok(t, `no table ${side.table}`);
      assert.ok(columnNames(t).includes(side.column), `${side.table}.${side.column}`);
    }
  }
});

test("the only join across domains goes through the published view", () => {
  const owner = (name) => table(name).owner;
  const crossing = MODEL.joins.filter((j) => owner(j.from.table) !== owner(j.to.table)
    && owner(j.from.table) !== "platform" && owner(j.to.table) !== "platform");
  assert.deepEqual(crossing, []);
  const intoFinance = MODEL.joins.filter((j) => owner(j.to.table) === "finance"
    && owner(j.from.table) !== "finance");
  assert.deepEqual(intoFinance.map((j) => j.from.table), ["distribution.shared.shipments_v1"]);
});

test("each table names its grain, and the grain is among its columns", () => {
  for (const t of MODEL.tables) {
    for (const key of t.grain.split(/\s*,\s*/)) assert.ok(columnNames(t).includes(key), `${t.name} ${key}`);
  }
});

test("the data model slide follows the ownership slide", () => {
  const ids = buildFrames({ stops: [] }).map((frame) => frame.id);
  assert.equal(ids.indexOf("dataModel"), ids.indexOf("ownership") + 1);
});
