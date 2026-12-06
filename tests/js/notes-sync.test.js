import { test } from "node:test";
import assert from "node:assert/strict";

import { buildNotesPayload, formatElapsed } from "../../web/static/js/notes-sync.js";

test("formatElapsed formats milliseconds as m:ss and clamps negatives to 0:00", () => {
  assert.equal(formatElapsed(-5000), "0:00");
  assert.equal(formatElapsed(0), "0:00");
  assert.equal(formatElapsed(9500), "0:09");
  assert.equal(formatElapsed(65000), "1:05");
  assert.equal(formatElapsed(754000), "12:34");
});

test("buildNotesPayload packages current frame, next label, and notes for the popup", () => {
  const frames = [
    { id: "title", title: "Kestrel Group" },
    { id: "challenge", title: "The challenge" },
  ];
  const notesFor = (f) => ({ say: [`Say for ${f.id}`] });
  const labelOf = (f) => f?.title ?? "";

  const first = buildNotesPayload(frames, 0, notesFor, labelOf);
  assert.deepEqual(first, {
    type: "state",
    index: 0,
    total: 2,
    frameId: "title",
    label: "Kestrel Group",
    nextLabel: "The challenge",
    notes: { say: ["Say for title"] },
  });

  const last = buildNotesPayload(frames, 5, notesFor, labelOf);
  assert.equal(last.index, 1);
  assert.equal(last.frameId, "challenge");
  assert.equal(last.nextLabel, "");
});
