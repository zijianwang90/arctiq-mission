import { test } from "node:test";
import assert from "node:assert/strict";

import { ACTS, buildFrames } from "../../web/static/js/story.js";

const stop = (date, status = "silent_error") => ({ date, status, headline: {}, months: [] });
const TIMELINE = {
  stops: [
    stop("2025-11-30", "matches"),
    stop("2025-12-02"),
    stop("2025-12-04"),
    stop("2025-12-10"),
  ],
};

test("every frame belongs to a known act, in act order", () => {
  const frames = buildFrames(TIMELINE);
  const order = ACTS.map((act) => act.id);
  const seen = frames.map((frame) => order.indexOf(frame.act));
  assert.ok(seen.every((index) => index >= 0));
  assert.deepEqual(seen, [...seen].sort((a, b) => a - b));
});

test("recorded stops appear in date order, each once", () => {
  const dates = buildFrames(TIMELINE)
    .filter((frame) => frame.kind === "stop")
    .map((frame) => frame.stop.date);
  assert.deepEqual(dates, ["2025-11-30", "2025-12-02", "2025-12-04", "2025-12-10"]);
});

test("the rename event comes after the baseline and before the first December stop", () => {
  const frames = buildFrames(TIMELINE);
  const index = (predicate) => frames.findIndex(predicate);
  const baseline = index((f) => f.kind === "stop" && f.stop.date === "2025-11-30");
  const rename = index((f) => f.kind === "event" && f.id === "rename");
  const firstDecember = index((f) => f.kind === "stop" && f.stop.date === "2025-12-02");
  assert.ok(baseline < rename && rename < firstDecember);
});

test("the discovery stop is marked so the page can reveal the gap", () => {
  const discovery = buildFrames(TIMELINE).find((f) => f.kind === "stop" && f.discovery);
  assert.equal(discovery.stop.date, "2025-12-10");
});

test("before discovery, December stops are marked as unnoticed", () => {
  const stops = buildFrames(TIMELINE).filter((f) => f.kind === "stop");
  assert.deepEqual(
    stops.map((f) => f.noticed),
    [true, false, false, true],
  );
});

test("each stop frame carries the stops up to it, for the chart", () => {
  const frame = buildFrames(TIMELINE).find((f) => f.kind === "stop" && f.stop.date === "2025-12-04");
  assert.deepEqual(frame.history.map((s) => s.date), ["2025-11-30", "2025-12-02", "2025-12-04"]);
});

test("a missing recording is shown as a placeholder instead of breaking the story", () => {
  const frames = buildFrames({ stops: [] });
  const placeholder = frames.find((f) => f.kind === "missing");
  assert.ok(placeholder);
  assert.match(placeholder.body, /record_legacy_timeline\.py/);
  assert.ok(frames.some((f) => f.kind === "slide"));
});

test("acts not built yet are announced as coming next", () => {
  const frames = buildFrames(TIMELINE);
  for (const act of ACTS.filter((a) => !a.ready)) {
    assert.ok(frames.some((f) => f.act === act.id && f.kind === "slide" && f.upcoming));
  }
});

test("frame ids are unique so the URL can point at a frame", () => {
  const ids = buildFrames(TIMELINE).map((f) => f.id);
  assert.equal(new Set(ids).size, ids.length);
});

test("the design act shows the permissions drawn from grants.yaml, then the two Finance roles", () => {
  const ids = buildFrames(TIMELINE).filter((f) => f.act === "design").map((f) => f.id);
  assert.deepEqual(ids, ["ownership", "flow", "controls", "permissions", "roles", "determinism"]);
  const frames = buildFrames(TIMELINE);
  assert.equal(frames.find((f) => f.id === "permissions").diagram, "permissions");
  assert.equal(frames.find((f) => f.id === "roles").diagram, "roles");
});

test("the data flow follows ownership and is drawn as the flow diagram", () => {
  const flow = buildFrames(TIMELINE).find((f) => f.id === "flow");
  assert.equal(flow.diagram, "flow");
});
