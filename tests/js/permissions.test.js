import { test } from "node:test";
import assert from "node:assert/strict";

import { accessLevel, accessMatrix, readable, domainOf } from "../../web/static/js/permissions.js";

// A small model in the shape of /api/grants: one catalog the platform owns.
const MODEL = {
  principals: [
    { key: "platform", kind: "service_principal", name: "Arctiq GitHub Actions" },
    { key: "dist_deployer", kind: "service_principal", name: "kestrel-distribution-deployer" },
    { key: "engineers", kind: "group", name: "finance_engineers" },
    { key: "analysts", kind: "group", name: "finance_analysts" },
  ],
  objects: [
    { catalog: "dist", schema: null, owner: "platform",
      grants: { dist_deployer: ["USE CATALOG"], engineers: ["USE CATALOG"] } },
    { catalog: "dist", schema: "raw", owner: "dist_deployer",
      grants: { dist_deployer: ["ALL PRIVILEGES"],
                platform: ["USE SCHEMA", "READ VOLUME", "WRITE VOLUME"] } },
    { catalog: "dist", schema: "shared", owner: "platform",
      grants: { engineers: ["USE SCHEMA", "SELECT"], analysts: ["USE SCHEMA", "SELECT"] } },
  ],
};

test("the owner of a schema owns it", () => {
  assert.equal(accessLevel(MODEL, "dist", "raw", "dist_deployer"), "owns");
  assert.equal(accessLevel(MODEL, "dist", "shared", "platform"), "owns");
});

test("SELECT with USE SCHEMA and USE CATALOG reads", () => {
  assert.equal(accessLevel(MODEL, "dist", "shared", "engineers"), "reads");
});

test("a schema grant without USE CATALOG on the catalog gives no access", () => {
  assert.equal(accessLevel(MODEL, "dist", "shared", "analysts"), "none");
});

test("the catalog owner needs no USE CATALOG grant", () => {
  assert.equal(accessLevel(MODEL, "dist", "raw", "platform"), "delivers");
});

test("no privileges means no access", () => {
  assert.equal(accessLevel(MODEL, "dist", "raw", "engineers"), "none");
});

test("the matrix has a row per schema and a cell per principal", () => {
  const matrix = accessMatrix(MODEL);
  assert.deepEqual(matrix.principals.map((p) => p.key),
    ["platform", "dist_deployer", "engineers", "analysts"]);
  assert.equal(matrix.catalogs.length, 1);
  assert.deepEqual(matrix.catalogs[0].rows.map((r) => r.schema), ["raw", "shared"]);
  assert.deepEqual(matrix.catalogs[0].rows[1].cells, ["owns", "none", "reads", "none"]);
});

test("readable lists the schemas a principal owns or reads", () => {
  assert.deepEqual(readable(MODEL, "engineers"), ["dist.shared"]);
  assert.deepEqual(readable(MODEL, "analysts"), []);
  assert.deepEqual(readable(MODEL, "dist_deployer"), ["dist.raw"]);
});

test("each principal takes its domain's colour; the platform's is its own", () => {
  assert.deepEqual(
    ["platform", "distribution_deployer", "distribution_engineers", "finance_deployer",
     "finance_engineers", "finance_analysts"].map(domainOf),
    ["platform", "distribution", "distribution", "finance", "finance", "finance"]);
});
