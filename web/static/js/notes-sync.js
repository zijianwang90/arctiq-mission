// Shared protocol and helpers between the main presentation window and the
// independent speaker notes popup window.

export const NOTES_CHANNEL = "kestrel-presenter";
export const NOTES_STATE_KEY = "kestrel-presenter-state";

export function formatElapsed(ms) {
  const seconds = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function buildNotesPayload(frames, index, notesForFn, labelFn) {
  const safeIndex = Math.max(0, Math.min(index, Math.max(0, frames.length - 1)));
  const frame = frames[safeIndex] ?? null;
  const next = frames[safeIndex + 1] ?? null;
  return {
    type: "state",
    index: safeIndex,
    total: frames.length,
    frameId: frame?.id ?? "",
    label: labelFn(frame),
    nextLabel: next ? labelFn(next) : "",
    notes: notesForFn(frame),
  };
}
