import { test } from "node:test";
import assert from "node:assert/strict";

import { NOTES, notesFor } from "../../web/static/js/notes.js";
import { buildFrames } from "../../web/static/js/story.js";

const stop = (date, status = "silent_error") => ({ date, status, headline: {}, months: [] });
const LEGACY = {
  stops: ["2025-11-30", "2025-12-02", "2025-12-04", "2025-12-06", "2025-12-08", "2025-12-10"]
    .map((date) => stop(date)),
};
const PLATFORM = { stops: ["2025-11-30", "2025-12-10", "2025-12-31"].map((d) => stop(d, "matches")) };
const GENIE = { main: { passed: 20, asked: 20, questions: [] },
                control: { passed: 15, asked: 20, questions: [] } };
const FRAMES = buildFrames(LEGACY, { platform: PLATFORM, genie: GENIE });

test("every frame of the recorded presentation has something to say", () => {
  for (const frame of FRAMES) {
    const notes = notesFor(frame);
    assert.ok(notes?.say?.length, `no notes for ${frame.id}`);
    assert.ok(notes.say.every((line) => typeof line === "string" && line.trim()), frame.id);
    assert.ok((notes.do ?? []).every((line) => typeof line === "string" && line.trim()), frame.id);
  }
});

test("no notes are written for a frame the presentation no longer has", () => {
  const ids = new Set(FRAMES.map((frame) => frame.id));
  assert.deepEqual(Object.keys(NOTES).filter((id) => !ids.has(id)), []);
});

test("the runbook's live steps appear on the frames where they happen", () => {
  const steps = (id) => notesFor(FRAMES.find((frame) => frame.id === id)).do.join(" ");
  assert.match(steps("rebuild"), /0 changes needed/);
  assert.match(steps("denial"), /check_permissions\.py --target ci --profile arctiq-finance/);
  assert.match(steps("pr-breaking"), /#13/);
  assert.match(steps("genieHow"), /What was our total revenue in 2025\?/);
});

test("a December stop recorded on another date still gets notes", () => {
  const frames = buildFrames({ stops: [stop("2025-11-30"), stop("2025-12-05")] });
  assert.ok(notesFor(frames.find((frame) => frame.id === "stop-2025-12-05")).say.length);
});

test("a placeholder for a missing recording tells the presenter what to do", () => {
  const placeholder = buildFrames({ stops: [] }).find((frame) => frame.kind === "missing");
  assert.ok(notesFor(placeholder).do.length);
});

test("the controls notes name each control on the slide, in order", async () => {
  const { CONTROLS } = await import("../../web/static/js/flow.js");
  const ordinals = ["One", "Two", "Three", "Four"];
  assert.equal(CONTROLS.length, ordinals.length);
  CONTROLS.forEach((control, index) => {
    const opening = `${ordinals[index]}, ${control.title.toLowerCase()}:`;
    assert.ok(NOTES.controls.say.some((line) => line.toLowerCase().startsWith(opening.toLowerCase())),
      `no line opens with "${opening}"`);
  });
});

test("the projection note says the gate catches a view left on the old column name", () => {
  const said = NOTES.controls.say;
  const one = said.findIndex((line) => line.startsWith("One, explicit projection:"));
  const two = said.findIndex((line) => line.startsWith("Two,"));
  const projection = said.slice(one, two).join(" ");
  assert.match(projection, /UNRESOLVED_COLUMN/);
  assert.match(projection, /gate builds the pull request's view/);
  assert.match(projection, /With SELECT star, there'd be no error/);
});

test("the reference answer is introduced where it first appears and closes the third failure", () => {
  const said = (id) => NOTES[id].say.join(" ");
  assert.match(said("title"), /seed/);
  assert.match(said("stop-2025-11-30"), /not on Databricks/);
  assert.match(said("platform-2025-12-10"), /third failure/);
});

test("the limits notes answer whether Finance can query during a compatible rename", () => {
  const say = notesFor(FRAMES.find((frame) => frame.id === "limits")).say.join(" ");
  assert.match(say, /compatible rename/);
  assert.match(say, /two pull requests/);
});
