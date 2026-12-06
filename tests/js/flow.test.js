import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

import { CONTROLS, DAY, FLOW, OWNERSHIP } from "../../web/static/js/flow.js";
import { accessLevel } from "../../web/static/js/permissions.js";

// A minimal reader for src/platform/grants.yaml, in the shape of /api/grants.
// It handles only that file's layout: block mappings and flow lists.
function grantsModel() {
  const text = fs.readFileSync(new URL("../../src/platform/grants.yaml", import.meta.url), "utf8");
  const objects = [];
  let section = null, catalog = null, current = null, inSchemas = false;
  for (const raw of text.split("\n")) {
    const line = raw.replace(/\s+#.*$/, "");
    if (!line.trim() || line.trimStart().startsWith("#")) continue;
    const indent = line.length - line.trimStart().length;
    const [key, value] = line.trim().split(/:\s*/, 2);
    if (indent === 0) { section = key; continue; }
    if (section !== "catalogs") continue;
    if (indent === 2) {
      catalog = key;
      inSchemas = false;
      current = { catalog, schema: null, owner: null, grants: {} };
      objects.push(current);
    } else if (indent === 4 && key === "schemas") {
      inSchemas = true;
    } else if (indent === 6 && inSchemas) {
      current = { catalog, schema: key, owner: null, grants: {} };
      objects.push(current);
    } else if (key === "owner") {
      current.owner = value;
    } else if (value?.startsWith("[")) {
      current.grants[key] = value.replace(/^\[|\]$/g, "").split(",").map((p) => p.trim());
    }
  }
  return { objects };
}

test("the reader sees all ten catalogs and schemas", () => {
  const model = grantsModel();
  assert.equal(model.objects.length, 10);
  assert.equal(accessLevel(model, "kestrel_finance", "gold", "finance_analysts"), "reads");
});

test("the flow runs from delivery to Genie, with the gate before publishing", () => {
  assert.deepEqual(FLOW.map((s) => s.id),
    ["deliver", "distribution", "gate", "publish", "finance", "genie"]);
});

test("a rename meets the four controls in the order it travels, gate before publish", () => {
  assert.deepEqual(CONTROLS.map((c) => c.id), ["projection", "contract", "gate", "publish"]);
  assert.deepEqual(CONTROLS.filter((c) => c.gate).map((c) => c.id), ["gate"]);
  for (const control of CONTROLS) {
    for (const field of ["where", "title", "what", "stops"]) assert.ok(control[field], `${control.id}.${field}`);
  }
});

test("every stage's identity has the access the diagram claims, per grants.yaml", () => {
  const model = grantsModel();
  for (const stage of FLOW) {
    for (const target of stage.touches) {
      const [catalog, schema] = target.schema.split(".");
      assert.equal(accessLevel(model, catalog, schema, stage.runsAs), target.access,
        `${stage.id}: ${stage.runsAs} on ${target.schema}`);
    }
  }
});

test("Finance's pipeline reads Distribution only through shared", () => {
  const finance = FLOW.find((s) => s.id === "finance");
  const distribution = finance.touches.filter((t) => t.schema.startsWith("kestrel_distribution."));
  assert.deepEqual(distribution, [{ schema: "kestrel_distribution.shared", access: "reads" }]);
});

// The day shown on the slide must match the generated files and the recorded
// report. Both are untracked, so CI skips this; run npm test locally after
// generating data and recording the timeline.
const root = new URL("../../", import.meta.url);
const generated = new URL("data/generated/", root);
const report = new URL("evidence/dev/report-platform-2025-12-10.json", root);
const local = fs.existsSync(generated) && fs.existsSync(report);

test("the day on the data flow slide matches the generated files and the report",
  { skip: !local && "no generated data or recorded evidence" }, () => {
    const file = (path) => fs.readFileSync(new URL(path, generated), "utf8").trim().split("\n");
    const events = file(`raw/distribution/shipments/${DAY.date}.jsonl`).map((line) => JSON.parse(line));
    const orderLines = file(`raw/finance/order_lines/${DAY.date}.csv`).slice(1);
    const ids = new Set(events.map((e) => e.event_id));
    const [header, ...rows] = file("defects.csv");
    const col = header.split(",");
    const defects = rows.map((r) => r.split(",")).filter((r) => ids.has(r[col.indexOf("event_id")]));
    const count = (outcome) => defects.filter((r) => r[col.indexOf("outcome")] === outcome).length;
    const lines = new Set(events.map((e) => e.shipment_line_id));
    const gold = JSON.parse(fs.readFileSync(report, "utf8")).months.at(-1).reported;

    assert.deepEqual({
      shipmentEvents: events.length, orderLines: orderLines.length,
      recovered: count("recovered"), removed: count("removed_by_deduplication"),
      quarantined: count("quarantined"), silverAdded: lines.size - count("quarantined"),
      freight: gold.freight, grossMargin: gold.gross_margin,
    }, (({ date, ...figures }) => figures)(DAY));
  });

test("the ownership diagram colours each schema by its owner in grants.yaml", () => {
  const model = grantsModel();
  for (const domain of OWNERSHIP.domains) {
    for (const { schema, owner } of domain.schemas) {
      const object = model.objects.find((o) => o.catalog === domain.catalog && o.schema === schema);
      assert.equal(object?.owner, owner, `${domain.catalog}.${schema}`);
    }
    const catalog = model.objects.find((o) => o.catalog === domain.catalog && o.schema === null);
    assert.equal(catalog.owner, "platform", domain.catalog);
  }
});
