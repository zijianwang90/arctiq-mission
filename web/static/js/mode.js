// The label in the top bar: whether the page is live, replaying a server's
// evidence, or a static snapshot, and where its figures came from.

import { formatDate } from "./format.js";

export function modeLabel(info) {
  if (!info) return { text: "Replay", live: false };
  if (!info.read_only) return { text: `Live · ${info.target}`, live: true };
  if (info.exported_at) {
    const exported = formatDate(info.exported_at.slice(0, 10)).split(", ").slice(1).join(", ");
    const evidence = (info.evidence_commits ?? []).join(", ");
    return { text: `Recorded snapshot · evidence ${evidence} · exported ${exported}`, live: false };
  }
  return { text: `Replay · ${info.target}`, live: false };
}
