import { test } from "node:test";
import assert from "node:assert/strict";

import { freightSeries, renderFreightChart, scale } from "../../web/static/js/chart.js";

const stop = (date, current_month, reference_freight, reported_freight) => ({
  date,
  current_month,
  headline: { reference_freight, reported_freight },
});

const HISTORY = [
  stop("2025-11-30", "2025-11", "144245.98", "144245.98"),
  stop("2025-12-02", "2025-12", "7000.00", null),
  stop("2025-12-04", "2025-12", "15000.50", null),
];

test("December series starts at zero on the baseline and treats a missing report value as zero", () => {
  assert.deepEqual(freightSeries(HISTORY, "2025-12"), [
    { date: "2025-11-30", reference: 0, reported: 0, reportedMissing: false },
    { date: "2025-12-02", reference: 7000, reported: 0, reportedMissing: true },
    { date: "2025-12-04", reference: 15000.5, reported: 0, reportedMissing: true },
  ]);
});

test("a series for a month without stops is empty", () => {
  assert.deepEqual(freightSeries([], "2025-12"), []);
});

test("linear scale maps the domain onto the range", () => {
  const y = scale([0, 100], [200, 0]);
  assert.equal(y(0), 200);
  assert.equal(y(50), 100);
  assert.equal(y(100), 0);
});

test("scale with an empty domain does not divide by zero", () => {
  assert.equal(scale([0, 0], [200, 0])(0), 200);
});

test("chart has an accessible name and one line per series", () => {
  const svg = renderFreightChart(freightSeries(HISTORY, "2025-12"), { width: 480, height: 240 });
  assert.match(svg, /<svg[^>]*role="img"/);
  assert.match(svg, /<title[^>]*>[^<]*December freight/);
  assert.equal((svg.match(/class="series-line /g) || []).length, 2);
  assert.match(svg, /Carrier invoices/);
  assert.match(svg, /Finance report/);
});

test("chart shows the latest gap as a direct label", () => {
  const svg = renderFreightChart(freightSeries(HISTORY, "2025-12"), { width: 480, height: 240 });
  assert.match(svg, /\$15,000\.50/);
});

test("chart with no points renders an empty state, not NaN", () => {
  const svg = renderFreightChart([], { width: 480, height: 240 });
  assert.doesNotMatch(svg, /NaN/);
  assert.match(svg, /No December data yet/);
});
