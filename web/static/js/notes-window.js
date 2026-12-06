// Controller for the independent speaker notes popup window.
// Receives live slide state from the presentation window via BroadcastChannel
// and forwards keyboard / button navigation back to it.

import { NOTES_CHANNEL, NOTES_STATE_KEY, formatElapsed } from "./notes-sync.js";

const $ = (id) => document.getElementById(id);
const escape = (text) => String(text ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
  .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const channel = "BroadcastChannel" in window ? new BroadcastChannel(NOTES_CHANNEL) : null;
let startedAt = Date.now();

function tickTimer() {
  $("notes-timer").textContent = formatElapsed(Date.now() - startedAt);
}

function resetTimer() {
  startedAt = Date.now();
  tickTimer();
}

function render(payload) {
  if (!payload || payload.type !== "state") return;
  $("notes-position").textContent = payload.total ? `${payload.index + 1} / ${payload.total}` : "—";
  $("notes-title").textContent = payload.label || "Speaker notes";
  document.title = payload.label ? `${payload.label} · Speaker notes` : "Speaker notes · Kestrel Group";
  $("notes-prev").disabled = payload.index <= 0;
  $("notes-next-btn").disabled = payload.total > 0 && payload.index >= payload.total - 1;
  $("notes-next").textContent = payload.nextLabel ? `Next: ${payload.nextLabel}` : "Last frame";

  const notes = payload.notes;
  const list = (lines) => `<ul>${lines.map((line) => `<li>${escape(line)}</li>`).join("")}</ul>`;
  $("notes-body").innerHTML = notes ? `
    <section class="notes-say"><h2>Say</h2>${list(notes.say)}</section>
    ${notes.do?.length ? `<section class="notes-do"><h2>Do</h2>${list(notes.do)}</section>` : ""}`
    : `<p class="note">No notes for this frame.</p>`;
  $("notes-body").scrollTop = 0;
}

function send(message) {
  if (channel) channel.postMessage(message);
}

function loadCachedState() {
  try {
    const raw = localStorage.getItem(NOTES_STATE_KEY);
    if (raw) render(JSON.parse(raw));
  } catch { /* private mode or invalid JSON */ }
}

function main() {
  resetTimer();
  setInterval(tickTimer, 1000);
  $("notes-reset").addEventListener("click", resetTimer);
  $("notes-prev").addEventListener("click", () => send({ type: "navigate", delta: -1 }));
  $("notes-next-btn").addEventListener("click", () => send({ type: "navigate", delta: 1 }));

  document.addEventListener("keydown", (event) => {
    if (event.target.closest("input, select, textarea")) return;
    if (["ArrowRight", "PageDown", " "].includes(event.key)) {
      event.preventDefault();
      send({ type: "navigate", delta: 1 });
    } else if (["ArrowLeft", "PageUp"].includes(event.key)) {
      event.preventDefault();
      send({ type: "navigate", delta: -1 });
    } else if (event.key === "Home") {
      event.preventDefault();
      send({ type: "goto", index: 0 });
    } else if (event.key === "End") {
      event.preventDefault();
      send({ type: "goto", index: -1 });
    } else if (event.key === "r" || event.key === "R") {
      resetTimer();
    }
  });

  if (channel) {
    channel.addEventListener("message", (event) => {
      if (event.data?.type === "state") render(event.data);
    });
  }
  window.addEventListener("storage", (event) => {
    if (event.key === NOTES_STATE_KEY && event.newValue) {
      try { render(JSON.parse(event.newValue)); } catch { /* ignore */ }
    }
  });
  window.addEventListener("beforeunload", () => send({ type: "closed" }));

  loadCachedState();
  send({ type: "ready" });
}

main();
