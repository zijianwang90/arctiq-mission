import { test } from "node:test";
import assert from "node:assert/strict";

import { ACTS, buildFrames } from "../../web/static/js/story.js";

const stop = (date, status = "silent_error") => ({ date, status, headline: {}, months: [] });
const PLATFORM = {
  stops: [stop("2025-11-30", "matches"), stop("2025-12-10", "matches"), stop("2025-12-31", "matches")],
};
const GENIE = { main: { passed: 20, asked: 20, questions: [] },
                control: { passed: 15, asked: 20, questions: [] } };
const EXTRAS = { platform: PLATFORM, genie: GENIE };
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

test("every act is ready and nothing is announced as coming next", () => {
  assert.ok(ACTS.every((act) => act.ready));
  assert.ok(!buildFrames(TIMELINE, EXTRAS).some((f) => f.upcoming));
});

test("frame ids are unique so the URL can point at a frame", () => {
  const ids = buildFrames(TIMELINE).map((f) => f.id);
  assert.equal(new Set(ids).size, ids.length);
});

test("the design act shows the permissions drawn from grants.yaml, then the two Finance roles", () => {
  const ids = buildFrames(TIMELINE).filter((f) => f.act === "design").map((f) => f.id);
  assert.deepEqual(ids, ["ownership", "dataModel", "identities", "permissions", "roles", "flow", "controls"]);
  const frames = buildFrames(TIMELINE);
  assert.equal(frames.find((f) => f.id === "permissions").diagram, "permissions");
  assert.equal(frames.find((f) => f.id === "roles").diagram, "roles");
});

test("the data flow follows ownership and is drawn as the flow diagram", () => {
  const flow = buildFrames(TIMELINE).find((f) => f.id === "flow");
  assert.equal(flow.diagram, "flow");
});


test("the controls are drawn as the path a rename takes, not as a list", () => {
  const controls = buildFrames(TIMELINE).find((f) => f.id === "controls");
  assert.equal(controls.diagram, "controls");
  assert.deepEqual(controls.points, []);
});

test("with every recording, frames still follow the act order and have unique ids", () => {
  const frames = buildFrames(TIMELINE, EXTRAS);
  const order = ACTS.map((act) => act.id);
  const seen = frames.map((frame) => order.indexOf(frame.act));
  assert.ok(seen.every((index) => index >= 0));
  assert.deepEqual(seen, [...seen].sort((a, b) => a - b));
  const ids = frames.map((f) => f.id);
  assert.equal(new Set(ids).size, ids.length);
});

test("the migration loads the same history: the platform's November close is in it", () => {
  const migration = buildFrames(TIMELINE, EXTRAS).filter((f) => f.act === "migration");
  assert.deepEqual(migration.map((f) => f.id),
    ["rebuild", "cleaning", "denial", "platform-2025-11-30"]);
});

test("the replay blocks the breaking rename, merges the compatible one, then runs December", () => {
  const replay = buildFrames(TIMELINE, EXTRAS).filter((f) => f.act === "replay");
  assert.deepEqual(replay.map((f) => f.id),
    ["pr-breaking", "pr-compatible", "platform-2025-12-10", "platform-2025-12-31"]);
  assert.equal(replay[0].kind, "pullRequest");
  assert.equal(replay[0].outcome, "blocked");
  assert.equal(replay[1].outcome, "merged");
});

test("a platform stop carries the legacy stop of the same date for comparison", () => {
  const frames = buildFrames(TIMELINE, EXTRAS);
  const discovery = frames.find((f) => f.id === "platform-2025-12-10");
  assert.equal(discovery.kind, "platformStop");
  assert.equal(discovery.legacy.date, "2025-12-10");
  assert.equal(frames.find((f) => f.id === "platform-2025-12-31").legacy, undefined);
});

test("the questions act shows how answers are checked, the results, and the control", () => {
  const questions = buildFrames(TIMELINE, EXTRAS).filter((f) => f.act === "questions");
  assert.deepEqual(questions.map((f) => f.kind), ["slide", "genie", "genieControl"]);
  assert.equal(questions[1].results, GENIE.main);
});

test("the closing covers AI, Free Edition limits, recommendations, the evidence, then the backup", () => {
  const closing = buildFrames(TIMELINE, EXTRAS).filter((f) => f.act === "closing");
  assert.deepEqual(closing.map((f) => f.id), ["ai", "limits", "recommendations", "evidence", "determinism"]);
});

test("missing platform and Genie recordings become placeholders that name the command", () => {
  const frames = buildFrames(TIMELINE);
  const missing = frames.filter((f) => f.kind === "missing").map((f) => f.body).join(" ");
  assert.match(missing, /record_legacy_timeline\.py/);
  assert.match(missing, /run_ai_eval\.py/);
});

test("the identities and their access come before the data flow uses them", () => {
  const ids = buildFrames(TIMELINE, EXTRAS).map((f) => f.id);
  assert.deepEqual(ids.slice(ids.indexOf("ownership"), ids.indexOf("flow") + 1),
    ["ownership", "dataModel", "identities", "permissions", "roles", "flow"]);
});

test("how the numbers are regenerated is a backup frame after the closing evidence", () => {
  const ids = buildFrames(TIMELINE).map((f) => f.id);
  assert.deepEqual(ids.slice(-2), ["evidence", "determinism"]);
  assert.match(buildFrames(TIMELINE).at(-1).kicker, /^Backup/);
});

test("the migration slides link to the grant check and open the permission check", () => {
  const frames = buildFrames(TIMELINE);
  const actions = (id) => frames.find((f) => f.id === id).actions ?? [];
  assert.ok(actions("rebuild").some((action) =>
    /actions\/runs\/46692731973\/job\/142804284118#step:6:1$/.test(action.href)));
  assert.ok(actions("rebuild").some((action) => action.terminal === "check_permissions"));
  assert.ok(actions("denial").some((action) => action.terminal === "check_permissions"));
  for (const action of [...actions("rebuild"), ...actions("denial")]) {
    assert.ok(action.label.trim());
    assert.ok(Boolean(action.href) !== Boolean(action.terminal), action.label);
  }
});

test("buttons stay on the slides, not in the speaker notes", async () => {
  const { NOTES } = await import("../../web/static/js/notes.js");
  assert.deepEqual(Object.keys(NOTES).filter((id) => NOTES[id].actions), []);
});

test("the limits slide states the window after a compatible rename and how to avoid it", () => {
  const limits = buildFrames(TIMELINE).find((f) => f.id === "limits");
  const text = limits.points.join(" ");
  assert.match(text, /shipments_v1 is a view/);
  assert.match(text, /two pull requests/);
  assert.match(text, /table/);
});
