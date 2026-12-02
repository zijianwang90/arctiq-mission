// The presentation as a sequence of frames: slides, timeline stops recorded
// from the workspace, and story events between them.

export const ACTS = [
  { id: "challenge", label: "Challenge", ready: true },
  { id: "legacy", label: "Legacy system", ready: true },
  { id: "design", label: "New platform", ready: true },
  { id: "migration", label: "Migration", ready: false },
  { id: "replay", label: "Same change, new system", ready: false },
  { id: "questions", label: "Finance questions", ready: false },
  { id: "closing", label: "AI and recommendations", ready: false },
];

const BASELINE_END = "2025-11-30";
const RENAME_DATE = "2025-12-01";
const DISCOVERY_DATE = "2025-12-10";

const SLIDES = {
  title: {
    act: "challenge",
    kicker: "Arctiq Mission",
    title: "Kestrel Group: from one shared database to owned data products",
    lead: "A self-service data platform on Databricks Free Edition, told along one business timeline.",
    points: [],
  },
  challenge: {
    act: "challenge",
    kicker: "The challenge",
    title: "A ten-week backlog and a report that broke without anyone noticing",
    lead: "Leadership wants each business unit to own its data. The CIO worries about each unit doing things its own way.",
    points: [
      "Distribution owns warehouses and shipments. Finance owns revenue, cost, and margin reporting, and needs Distribution's freight.",
      "Last quarter, Distribution renamed a column. Finance's month-end report broke and nobody noticed for nine days.",
      "First we replay that incident on Kestrel's current setup, with the same synthetic data the new platform uses.",
    ],
  },
  legacySystem: {
    act: "legacy",
    kicker: "Act 1 · Before",
    title: "Today: both teams write to one shared schema",
    lead: "Distribution's loader appends shipment events with schema evolution on. Finance's report reads Distribution's table directly.",
    diagram: "legacy",
    points: [
      "No interface between the teams: the report depends on Distribution's internal column names.",
      "Both teams can change anything in the schema.",
      "The clock runs January to November on loader v1. Every month-end report matches the reference answer.",
    ],
  },
  whySilent: {
    act: "legacy",
    kicker: "Act 2 · Why nobody noticed",
    title: "Nothing failed, so nothing alerted",
    lead: "The rename did not break the report. It made the report quietly wrong.",
    points: [
      "Schema evolution added freight_cost_usd. The old freight_cost column is NULL for every new row.",
      "SUM ignores NULL. The report kept running and returned a plausible December margin.",
      "Three failures: a breaking change shipped, nothing checked it against its consumer, and no control compared the report with an independent source.",
    ],
  },
  ownership: {
    act: "design",
    kicker: "New platform · Ownership",
    title: "Domains own their data; the platform team owns the paved road",
    lead: "Each domain has its own catalog. Finance reads only what Distribution publishes.",
    diagram: "platform",
    points: [
      "Central platform: catalogs, permissions, contract and release standards, deployment workflow.",
      "Distribution: raw → silver → a published view, shared.shipments_v1.",
      "Finance: its own raw and silver data, the gold month-end margin model, and the Genie surface.",
    ],
  },
  flow: {
    act: "design",
    kicker: "New platform · Data flow",
    title: "From source files to a Finance answer, one owner per step",
    lead: "Each step runs as its own identity. The platform's steps sit between the domains: nothing reaches Finance until the gate passes.",
    diagram: "flow",
    points: [],
  },
  controls: {
    act: "design",
    kicker: "New platform · Preventing the incident",
    title: "A rename has to get past four controls",
    lead: "Each control answers one of the three failures.",
    points: [
      "Internal and public names are decoupled: shared.shipments_v1 is an explicit projection, so an internal rename changes nothing for Finance.",
      "Published contracts are append-only, checked in CI against main, even when the contract file is edited in the same pull request.",
      "The candidate view is built and Finance's month-end query runs against it before anything is published.",
      "Publishing is a separate job that runs only after the gate passes; a breaking change needs a new version.",
    ],
  },
  permissions: {
    act: "design",
    kicker: "New platform · Permissions",
    title: "Who owns and who reads each schema",
    lead: "Drawn from src/platform/grants.yaml, the file the reconciler applies on every deployment. A repeat run finds nothing to change.",
    diagram: "permissions",
    points: [],
  },
  roles: {
    act: "design",
    kicker: "New platform · Two kinds of Finance user",
    title: "Engineers build Finance's data; analysts read its reports",
    lead: "Users get access only through groups. Neither group can see Distribution's internal tables.",
    diagram: "roles",
    points: [
      "Checked on December 1, 2026 as the Finance test user, not as an administrator: 8 of 8 schemas behaved as grants.yaml says in each group, and Genie answered the 2025 revenue question correctly.",
      "A new group membership took about 13 minutes to apply in Unity Catalog, so a permission check after a membership change waits and retries.",
    ],
  },
  determinism: {
    act: "design",
    kicker: "New platform · Evidence you can rerun",
    title: "Every number on these pages can be regenerated",
    lead: "A seeded generator builds the ground truth, injects documented defects, and computes reference answers without any Databricks code.",
    points: [
      "731 generated files are checked against committed checksums, locally on Python 3.11 to 3.13 and on Databricks serverless (3.12).",
      "A clean rebuild takes about two minutes; a repeat run changes nothing.",
      "The reference answer is recomputed as of each timeline date, so a mid-month report can be compared fairly.",
    ],
  },
};

const UPCOMING = {
  migration: "Rebuild the new platform from the repository and load the same history: ownership, the shared interface, a permission denial, and a cleaning outcome.",
  replay: "The same rename arrives as a pull request. The required contract check blocks it, a compatible internal rename merges, and the December close stays correct.",
  questions: "A Finance user asks Genie about December. Each answer is compared with the reference.",
  closing: "Where AI helped and where it did not, Free Edition limits, and recommendations for a full workspace.",
};

function slide(id) {
  return { kind: "slide", id, ...SLIDES[id] };
}

function stopFrame(stop, history, { noticed, discovery = false }) {
  return { kind: "stop", id: `stop-${stop.date}`, act: "legacy", stop, history, noticed, discovery };
}

export function buildFrames(timeline) {
  const stops = [...(timeline?.stops ?? [])].sort((a, b) => a.date.localeCompare(b.date));
  const historyUntil = (date) => stops.filter((s) => s.date <= date);
  const frames = [slide("title"), slide("challenge"), slide("legacySystem")];

  if (stops.length === 0) {
    frames.push({
      kind: "missing",
      id: "missing-legacy",
      act: "legacy",
      title: "No legacy timeline recorded yet",
      body: "Run uv run python scripts/record_legacy_timeline.py --profile <profile> to record it.",
    });
  }

  for (const stop of stops.filter((s) => s.date <= BASELINE_END)) {
    frames.push(stopFrame(stop, historyUntil(stop.date), { noticed: true }));
  }
  frames.push({
    kind: "event",
    id: "rename",
    act: "legacy",
    date: RENAME_DATE,
    kicker: "Act 2 · Incident",
    title: "Distribution ships loader v2",
    body: "A tidy-up release renames freight_cost to freight_cost_usd. Distribution's tests pass. Nobody tells Finance, because nothing Finance uses is supposed to depend on it.",
  });
  for (const stop of stops.filter((s) => s.date > BASELINE_END)) {
    const discovery = stop.date === DISCOVERY_DATE;
    const noticed = stop.date >= DISCOVERY_DATE;
    frames.push(stopFrame(stop, historyUntil(stop.date), { noticed, discovery }));
  }
  frames.push(slide("whySilent"));
  frames.push(slide("ownership"), slide("flow"), slide("controls"), slide("permissions"), slide("roles"),
    slide("determinism"));

  for (const act of ACTS.filter((a) => !a.ready)) {
    frames.push({
      kind: "slide",
      id: `upcoming-${act.id}`,
      act: act.id,
      upcoming: true,
      kicker: "Coming next",
      title: act.label,
      lead: UPCOMING[act.id],
      points: [],
    });
  }
  return frames;
}
