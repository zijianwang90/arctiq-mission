import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

import { FLOW } from "../../web/static/js/flow.js";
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
