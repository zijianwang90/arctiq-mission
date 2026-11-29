import { test } from "node:test";
import assert from "node:assert/strict";

import { modeLabel } from "../../web/static/js/mode.js";

test("live server shows its target", () => {
  assert.deepEqual(modeLabel({ read_only: false, target: "dev" }), { text: "Live · dev", live: true });
});

test("read-only server replays its target's evidence", () => {
  assert.deepEqual(modeLabel({ read_only: true, target: "dev" }), { text: "Replay · dev", live: false });
});

test("static copy names when it was recorded and from which commits", () => {
  const build = {
    read_only: true,
    target: "recorded snapshot",
    exported_at: "2026-11-30T10:00:00Z",
    page_commit: "def5678",
    evidence_commits: ["abc1234"],
  };
  assert.deepEqual(modeLabel(build), {
    text: "Recorded snapshot · evidence abc1234 · exported Nov 30, 2026",
    live: false,
  });
});

test("unknown mode falls back to a plain replay label", () => {
  assert.deepEqual(modeLabel(undefined), { text: "Replay", live: false });
});
