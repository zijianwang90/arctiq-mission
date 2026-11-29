import { test } from "node:test";
import assert from "node:assert/strict";

import { formatDate, formatUsd, formatSignedUsd } from "../../web/static/js/format.js";

test("formats decimal strings as US dollars with grouping", () => {
  assert.equal(formatUsd("39308.06"), "$39,308.06");
  assert.equal(formatUsd("1155470.59"), "$1,155,470.59");
  assert.equal(formatUsd("0.00"), "$0.00");
  assert.equal(formatUsd("-12.50"), "−$12.50");
});

test("shows a missing value as an em dash, not zero", () => {
  assert.equal(formatUsd(null), "—");
  assert.equal(formatUsd(undefined), "—");
});

test("signed amounts show the direction", () => {
  assert.equal(formatSignedUsd("39308.06"), "+$39,308.06");
  assert.equal(formatSignedUsd("-5.00"), "−$5.00");
  assert.equal(formatSignedUsd("0.00"), "$0.00");
});

test("formats ISO dates without depending on the browser locale or time zone", () => {
  assert.equal(formatDate("2025-12-04"), "Thu, Dec 4, 2025");
  assert.equal(formatDate("2025-11-30"), "Sun, Nov 30, 2025");
  assert.equal(formatDate("2025-12-04", { short: true }), "Dec 4");
});
