// The presentation as a sequence of frames: slides, timeline stops recorded
// from the workspace, and story events between them.

export const ACTS = [
  { id: "challenge", label: "Challenge", ready: true },
  { id: "legacy", label: "Legacy system", ready: true },
  { id: "design", label: "New platform", ready: true },
  { id: "migration", label: "Migration", ready: true },
  { id: "replay", label: "Same change, new system", ready: true },
  { id: "questions", label: "Finance questions", ready: true },
  { id: "closing", label: "AI and recommendations", ready: true },
];

const BASELINE_END = "2025-11-30";

// Buttons on a slide: a link opens in a new tab; a terminal action asks the
// local server to open the named command in Ghostty (live mode only).
const GRANT_CHECK_STEP = {
  label: "Open the grant check in the clean rebuild run",
  href: "https://github.com/zijianwang90/arctiq-mission/actions/runs/46692731973/job/142804284118#step:6:1",
};
const PERMISSION_CHECK = {
  label: "Run the permission check in Ghostty",
  terminal: "check_permissions",
};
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
    lead: "The rename did not make the report fail. The report returned wrong numbers without an error.",
    points: [
      "Schema evolution added freight_cost_usd. The old freight_cost column is NULL for every new row.",
      "SUM ignores NULL. The report kept running and returned a plausible December margin.",
      "Three failures: a breaking change shipped, nothing checked it against its consumer, and no control compared the report with an independent source.",
    ],
  },
  ownership: {
    act: "design",
    kicker: "New platform · Ownership",
    title: "Two domain catalogs, one platform",
    lead: "Finance reads only the view Distribution publishes.",
    diagram: "ownership",
    points: [],
  },
  dataModel: {
    act: "design",
    kicker: "New platform · Data model",
    title: "One join crosses the boundary, through the published view",
    lead: "Finance joins shipments_v1 to its own order lines on order_line_id. Everything else stays inside one domain.",
    diagram: "dataModel",
    points: [],
  },
  identities: {
    act: "design",
    kicker: "New platform · Identities",
    title: "Who runs what",
    lead: "People get access only through groups. Jobs run only as service principals.",
    diagram: "identities",
    points: [],
  },
  flow: {
    act: "design",
    kicker: "New platform · Data flow",
    title: "One day of data: December 10, 2025",
    lead: "Every daily refresh runs these steps, each as one identity. Nothing reaches Finance until the gate passes.",
    diagram: "flow",
    points: [],
  },
  controls: {
    act: "design",
    kicker: "New platform · Preventing the incident",
    title: "A rename has to get past four controls",
    lead: "Each control answers one of the three failures.",
    diagram: "controls",
    points: [],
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
  rebuild: {
    act: "migration",
    kicker: "Act 3 · Migration",
    title: "The platform is rebuilt from the repository, not configured by hand",
    lead: "One administrator step per workspace. Everything else runs from GitHub Actions as the platform service principal.",
    points: [
      "Administrator, once: scripts/bootstrap_admin.py creates the domain service principals and the account groups, and lets the platform principal create catalogs.",
      "Platform principal, every deployment: catalogs, schemas, and volumes; grants reconciled against grants.yaml; the bundle's jobs and pipelines; source files; both domains' refreshes; the Genie space.",
      "On December 1, 2026, two clean rebuilds of ci gave identical results: 59 grant changes on the empty catalogs, then 0 on the check that follows; 56,337 shipments, 563 quarantined events, and 50,000 order lines matched row by row; 384 of 384 report cells matched.",
      "The first clean rebuild failed: the gate ran Finance's query before Finance had built its tables. Pull request #24 skips only that check on the very first publication.",
      "The administrator cannot read the ci catalogs: the platform principal owns them and grants the administrator nothing.",
    ],
    actions: [GRANT_CHECK_STEP, PERMISSION_CHECK],
  },
  cleaning: {
    act: "migration",
    kicker: "Act 3 · Messy data, clean outcome",
    title: "Every injected defect is either recovered or quarantined",
    lead: "The generator records each defect with its raw and expected value. The silver tables are compared with that specification row by row.",
    diagram: "defects",
    points: [
      "Example: SL-0000006 arrived with ship_date 2024-12-31T21:09:00-07:00. Converted to UTC, it shipped on 2025-01-01, so it belongs to January, not December.",
    ],
  },
  denial: {
    act: "migration",
    kicker: "Act 3 · The sharing boundary",
    title: "Finance reads the published view; Distribution's internals are denied",
    lead: "Run by the Finance test user with its own login, not as an administrator, on December 1, 2026.",
    diagram: "denial",
    points: [],
    actions: [PERMISSION_CHECK],
  },
  genieHow: {
    act: "questions",
    kicker: "Act 5 · Finance questions",
    title: "An answer counts only if it matches an independent calculation",
    lead: "Finance asks in plain English. Each answer is checked against the reference computed from the generator's ground truth, which shares no SQL with Genie or the pipelines.",
    points: [
      "The Genie space reads only Finance's gold tables, with instructions that define margin, freight share, and \"last month\".",
      "Ten questions, each asked twice in new conversations through the Conversation API. The result table is checked, not only the text: the value within a tolerance, and the label for \"which\" questions.",
      "A control space over the same tables without instructions or examples measures what the guidance contributes.",
      "On ci, the Finance test user asked the 2025 revenue question and Genie answered 56,879,101.56 USD, the reference.",
    ],
  },
  ai: {
    act: "closing",
    kicker: "Closing · AI",
    title: "Where AI helped, and where it needed checking",
    lead: "AI wrote most of the code. The workspace and the independent reference answers caught what it got wrong.",
    points: [
      "Development: Claude Code wrote the generator, pipelines, gate, scripts, and this page, test first. Every pipeline result is compared with a reference computed without Databricks.",
      "What only the real workspace revealed: Unity Catalog rejected workspace-local groups, only administrators may change pipeline owners, a new group membership took about 13 minutes to apply, a clean rebuild deadlocked the gate, and denial messages put the test user's email into the evidence.",
      "Genie: with definitions, 20 of 20 answers matched. Without them, 15 of 20, and every wrong answer was stated confidently, including zero freight for a month with no data: the same kind of silent error as the incident.",
      "So AI answers get the same control as the report: a check against an independent source.",
    ],
  },
  limits: {
    act: "closing",
    kicker: "Closing · Limits",
    title: "What Free Edition allowed, and what the design still leaves open",
    lead: "Everything shown ran on Databricks Free Edition. These are the limits found on the way, and one in the design itself.",
    points: [
      "One workspace and one metastore: dev, ci, and the gate's candidates are separated by catalog prefix and schema, not by workspace.",
      "Catalogs must be created with SQL on default storage; the catalogs API without a storage root fails.",
      "Unity Catalog grants need account groups. They were created through the workspace's account proxy and assigned to the workspace.",
      "Only administrators can change a pipeline's owner, so domain pipelines run as their deployers through run_as while the platform principal deploys them.",
      "Serverless compute and one serverless SQL warehouse only.",
      "In the design: shipments_v1 is a view over silver. After a compatible rename merges, the pipeline renames the silver column before the publish task replaces the view, so for a few minutes Finance's queries fail with an error, not a wrong number. Splitting the rename into two pull requests (add the new column, then drop the old one) avoids it; the full fix is to publish a table snapshot instead of a view.",
    ],
  },
  recommendations: {
    act: "closing",
    kicker: "Closing · In a full workspace",
    title: "What I would change for production",
    lead: "The model stays the same: each domain owns its schemas; the platform owns the catalogs, grants, contract gate, and CI/CD.",
    points: [
      "Separate workspaces for development, test, and production, with production deployments behind an approval.",
      "Groups from the identity provider through SCIM, and GitHub OIDC federation instead of a client secret (the current one expires on December 12, 2026).",
      "Each consuming domain contributes its own consumer test to the gate, as Finance's month-end query does now.",
      "Scheduled reconciliation of the report against an independent source, such as carrier invoices, with alerts. This is the control that would have caught the incident on day one.",
      "Metric views for business definitions, and the Genie evaluation in CI whenever the space changes.",
    ],
  },
  evidence: {
    act: "closing",
    kicker: "Closing · What was asked, and the evidence",
    title: "Every requirement has a command and a result behind it",
    lead: "All figures on these pages come from evidence files written by the scripts, at a recorded commit.",
    points: [
      "Deterministic rebuild: two clean rebuilds of ci with identical results, and a grant check that finds 0 changes.",
      "Domain ownership: grants.yaml reconciled on every deployment; the Finance test user's checks matched it 8 of 8 as analyst and as engineer.",
      "Messy synthetic data: 11,553 injected defects; silver and quarantine match the specification row by row.",
      "Versioned, tested, deployed: every change through a pull request with four required checks, deployed by GitHub Actions.",
      "The incident: the breaking rename is blocked (#13), the compatible rename merged (#12), and the December report matches the reference to the cent.",
      "Genie: 20 of 20 answers match the reference; the control without guidance, 15 of 20.",
    ],
  },
  determinism: {
    act: "closing",
    kicker: "Backup · Evidence you can rerun",
    title: "Every number on these pages can be regenerated",
    lead: "A seeded generator builds the ground truth, injects documented defects, and computes reference answers without any Databricks code.",
    points: [
      "731 generated files are checked against committed checksums, locally on Python 3.11 to 3.13 and on Databricks serverless (3.12).",
      "A clean rebuild takes about two minutes; a repeat run changes nothing.",
      "The reference answer is recomputed as of each timeline date, so a mid-month report can be compared fairly.",
    ],
  },
};

function slide(id) {
  return { kind: "slide", id, ...SLIDES[id] };
}

const PULL_REQUESTS = [
  {
    id: "pr-breaking",
    number: 13,
    outcome: "blocked",
    kicker: "Act 4 · The same rename, as a pull request",
    title: "Exposing freight_cost_usd in the published view is blocked",
    body: "Distribution's change renames the column in shipments_v1 itself. The workspace gate builds the candidate view and finds that it no longer matches its contract. GitHub will not merge it, and nothing is published.",
    checks: [
      ["python", "pass"], ["javascript", "pass"], ["contract compatibility", "pass"],
      ["workspace contract gate", "fail: freight_cost: missing from the view; freight_cost_usd: in the view but not in the contract"],
    ],
  },
  {
    id: "pr-compatible",
    number: 12,
    outcome: "merged",
    kicker: "Act 4 · A compatible rename",
    title: "Renaming the internal column merges",
    body: "The silver column becomes freight_cost_usd, and shipments_v1 projects it back to freight_cost. The gate ran Finance's month-end query on the candidate: 352 of 352 report rows identical. Distribution keeps its freedom to change internals.",
    checks: [
      ["python", "pass"], ["javascript", "pass"], ["contract compatibility", "pass"],
      ["workspace contract gate", "pass: contract, data, and Finance's report unchanged"],
    ],
  },
];

function platformFrames(platform, legacyStops) {
  const stops = [...(platform?.stops ?? [])].sort((a, b) => a.date.localeCompare(b.date));
  const frame = (stop, act) => {
    const legacy = legacyStops.find((s) => s.date === stop.date && s.date > BASELINE_END);
    return { kind: "platformStop", id: `platform-${stop.date}`, act, stop,
             ...(legacy ? { legacy } : {}) };
  };
  return {
    migration: stops.filter((s) => s.date <= BASELINE_END).map((s) => frame(s, "migration")),
    replay: stops.filter((s) => s.date > BASELINE_END).map((s) => frame(s, "replay")),
  };
}

function missing(id, act, title, command) {
  return { kind: "missing", id, act, title, body: command };
}

function stopFrame(stop, history, { noticed, discovery = false }) {
  return { kind: "stop", id: `stop-${stop.date}`, act: "legacy", stop, history, noticed, discovery };
}

export function buildFrames(timeline, { platform, genie } = {}) {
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
    body: "Loader v2 renames freight_cost to freight_cost_usd. Distribution's tests pass. Nobody tells Finance, because nothing Finance uses is supposed to depend on it.",
  });
  for (const stop of stops.filter((s) => s.date > BASELINE_END)) {
    const discovery = stop.date === DISCOVERY_DATE;
    const noticed = stop.date >= DISCOVERY_DATE;
    frames.push(stopFrame(stop, historyUntil(stop.date), { noticed, discovery }));
  }
  frames.push(slide("whySilent"));
  frames.push(slide("ownership"), slide("dataModel"), slide("identities"), slide("permissions"), slide("roles"), slide("flow"), slide("controls"));

  const platformStops = platformFrames(platform, stops);
  const record = "uv run python scripts/record_legacy_timeline.py --profile <profile>";
  frames.push(slide("rebuild"), slide("cleaning"), slide("denial"));
  if (platformStops.migration.length) frames.push(...platformStops.migration);
  else frames.push(missing("missing-platform", "migration", "No platform timeline recorded yet", record));

  frames.push(...PULL_REQUESTS.map((pr) => ({ kind: "pullRequest", act: "replay", ...pr })));
  frames.push(...platformStops.replay);

  frames.push(slide("genieHow"));
  if (genie?.main) {
    frames.push({ kind: "genie", id: "genie-results", act: "questions", results: genie.main });
    if (genie.control) {
      frames.push({ kind: "genieControl", id: "genie-control", act: "questions",
                    results: genie.main, control: genie.control });
    }
  } else {
    frames.push(missing("missing-genie", "questions", "No Genie evaluation recorded yet",
                        "uv run python scripts/run_ai_eval.py --profile <profile> --repeat 2"));
  }

  frames.push(slide("ai"), slide("limits"), slide("recommendations"), slide("evidence"));
  // Backup: shown only if someone asks where the reference answers come from.
  frames.push(slide("determinism"));
  return frames;
}
