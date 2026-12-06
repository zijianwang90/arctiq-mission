// Wires the frames to the page: navigation, rendering, and operator actions.

import { freightSeries, renderFreightChart } from "./chart.js";
import { CONTROLS, FLOW, OWNERSHIP } from "./flow.js";
import { formatDate, formatExpected, formatSignedUsd, formatUsd } from "./format.js";
import { modeLabel } from "./mode.js";
import { MODEL } from "./model.js";
import { notesFor } from "./notes.js";
import { NOTES_CHANNEL, NOTES_STATE_KEY, buildNotesPayload } from "./notes-sync.js";
import { accessMatrix, domainOf, readable } from "./permissions.js";
import { ACTS, buildFrames } from "./story.js";

const $ = (id) => document.getElementById(id);
const escape = (text) => String(text ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
  .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const state = { frames: [], index: 0, health: { read_only: true, target: "replay" }, grants: null,
                notesWin: null };
const notesChannel = "BroadcastChannel" in window ? new BroadcastChannel(NOTES_CHANNEL) : null;

// Data ---------------------------------------------------------------------

async function getJson(url) {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response.json();
}

async function loadHealth() {
  try {
    return await getJson("api/health");
  } catch {
    // A static copy has no API; its build record describes the snapshot.
    return getJson("data/build.json").catch(() => undefined);
  }
}

async function loadTimeline(system = "legacy") {
  try {
    return await getJson(`api/timeline/${system}`);
  } catch {
    // A static copy of the page ships the recorded timeline as a file.
    return getJson(`data/timeline-${system}.json`).catch(() => ({ stops: [] }));
  }
}

async function loadGenie() {
  try {
    return await getJson("api/genie");
  } catch {
    return getJson("data/genie.json").catch(() => ({ main: null, control: null }));
  }
}

async function loadFrames() {
  const [legacy, platform, genie] = await Promise.all([
    loadTimeline("legacy"), loadTimeline("platform"), loadGenie()]);
  return buildFrames(legacy, { platform, genie });
}

async function loadGrants() {
  try {
    return await getJson("api/grants");
  } catch {
    return getJson("data/grants.json").catch(() => null);
  }
}

// Rendering ----------------------------------------------------------------

function renderPoints(points) {
  if (!points?.length) return "";
  return `<ul class="points">${points.map((p) => `<li>${escape(p)}</li>`).join("")}</ul>`;
}

const DIAGRAMS = {
  legacy: `
    <div class="diagram legacy" role="img" aria-label="Distribution and Finance loaders both write to one shared schema; the month-end report reads it directly">
      <div class="box dom dom-distribution"><strong>Distribution loader</strong><small>appends shipment events</small></div>
      <div class="arrow">writes →</div>
      <div class="box shared"><strong>kestrel_legacy.shared_db</strong><small>shipments · order_lines · products · warehouses</small></div>
      <div class="arrow">← writes</div>
      <div class="box dom dom-finance"><strong>Finance loader</strong><small>appends order lines</small></div>
      <div class="box wide dom dom-finance"><strong>month_end_report</strong><small>Finance's report reads Distribution's shipments table directly</small></div>
    </div>`,
};

const OWNER_CLASS = { distribution_deployer: "distribution", finance_deployer: "finance", platform: "platform" };

function ownershipDiagram() {
  const chip = (s) => `<span class="own-chip ${OWNER_CLASS[s.owner]}${s.published ? " published" : ""}">
    <code>${escape(s.schema)}</code>${s.note ? `<small>${escape(s.note)}</small>` : ""}</span>`;
  const domain = (d) => `
    <div class="own-domain">
      <p class="own-head"><strong class="${d.label.toLowerCase()}">${escape(d.label)}</strong> <code>${escape(d.catalog)}</code></p>
      <div class="own-chain">${d.schemas.map(chip).join('<span class="own-arrow" aria-hidden="true">→</span>')}</div>
    </div>`;
  const [distribution, finance] = OWNERSHIP.domains;
  return `
    <div class="ownership" role="img" aria-label="Two domain catalogs. Distribution owns raw and silver and publishes shared.shipments_v1, which the platform owns; Finance reads only that view and owns raw, silver, and gold. The platform owns both catalogs, grants, the contract gate, and CI/CD.">
      ${domain(distribution)}
      <div class="own-link"><span>reads only this</span>→</div>
      ${domain(finance)}
      <div class="own-platform"><strong>Platform</strong>${OWNERSHIP.platform.map((item) =>
        `<span class="own-chip platform">${escape(item)}</span>`).join("")}</div>
      <p class="own-legend">Owner in Unity Catalog:
        <span class="own-key distribution">Distribution SP</span>
        <span class="own-key finance">Finance SP</span>
        <span class="own-key platform">Platform SP</span></p>
    </div>`;
}

const IDENTITIES = {
  servicePrincipals: [
    ["platform", "Platform SP", "Creates catalogs, applies grants, runs the gate and publish. Deployed from GitHub Actions."],
    ["distribution_deployer", "Distribution SP", "Runs Distribution's pipeline."],
    ["finance_deployer", "Finance SP", "Runs Finance's pipeline."],
  ],
  groups: [
    ["distribution_engineers", "Distribution engineers", "Build Distribution's data."],
    ["finance_engineers", "Finance engineers", "Build Finance's data."],
    ["finance_analysts", "Finance analysts", "Read Finance's reports and ask Genie."],
  ],
};

// The colour classes for a principal: its domain, or the platform.
const dom = (principal) => `dom dom-${domainOf(principal)}`;

function identitiesDiagram() {
  const column = (title, sub, rows) => `
    <div class="card"><h2>${title}</h2><p class="sub">${sub}</p>
      <dl class="identity-list">${rows.map(([key, name, what]) =>
        `<dt class="${dom(key)} dom-dot">${escape(name)}</dt><dd>${escape(what)}</dd>`).join("")}</dl></div>`;
  return `<div class="identities">
    ${column("Service principals", "Run jobs. Nobody signs in as them.", IDENTITIES.servicePrincipals)}
    ${column("Groups", "For people.", IDENTITIES.groups)}
  </div>`;
}

const PRINCIPAL_LABELS = {
  platform: ["Platform", "CI service principal"],
  distribution_deployer: ["Distribution", "deployer"],
  finance_deployer: ["Finance", "deployer"],
  distribution_engineers: ["Distribution", "engineers"],
  finance_engineers: ["Finance", "engineers"],
  finance_analysts: ["Finance", "analysts"],
};
const LEVELS = {
  owns: "Owns",
  reads: "Reads",
  delivers: "Delivers files",
  none: "—",
};
const SCHEMA_NOTES = {
  raw: "source files and raw tables",
  silver: "cleaned internal tables",
  silver_candidate: "gate: a pull request's silver",
  shared: "published interface",
  shared_candidate: "gate: candidate interface",
  gold: "month-end reporting",
};

function principalHeader(principal) {
  const [name, role] = PRINCIPAL_LABELS[principal.key] ?? [principal.name, principal.kind];
  const kind = principal.kind === "group" ? "group" : "service principal";
  return `<th scope="col" class="${dom(principal.key)} dom-top" title="${escape(principal.name)} (${kind})"><span>${escape(name)}</span><small>${escape(role)}</small></th>`;
}

function permissionsDiagram(model) {
  if (!model) return `<p class="note">The access model could not be loaded.</p>`;
  const matrix = accessMatrix(model);
  const label = (key) => (PRINCIPAL_LABELS[key] ?? [key, ""]).join(" ");
  const body = matrix.catalogs.map((catalog) => `
    <tr class="catalog-row"><th scope="rowgroup" colspan="${matrix.principals.length + 1}">
      <code>${escape(catalog.name)}</code> <small>catalog owned by ${escape(label(catalog.owner))}</small></th></tr>
    ${catalog.rows.map((row) => `
      <tr class="${row.schema === "shared" ? "interface" : ""}">
        <th scope="row"><code>${escape(row.schema)}</code><small>${escape(SCHEMA_NOTES[row.schema] ?? "")}</small></th>
        ${row.cells.map((level) => `<td class="access ${level}">${LEVELS[level]}</td>`).join("")}
      </tr>`).join("")}`).join("");
  return `
    <div class="permissions-wrap">
      <table class="permissions" aria-label="Access to each schema by principal, from grants.yaml">
        <thead><tr><th scope="col">Schema</th>${matrix.principals.map(principalHeader).join("")}</tr></thead>
        <tbody>${body}</tbody>
      </table>
      <p class="legend permissions-legend">
        <span class="access owns">Owns</span> builds and changes it
        <span class="access reads">Reads</span> SELECT through USE CATALOG and USE SCHEMA
        <span class="access delivers">Delivers files</span> writes source files into the landing volume
      </p>
    </div>`;
}

function rolesDiagram(model) {
  if (!model) return `<p class="note">The access model could not be loaded.</p>`;
  const schemas = model.objects.filter((o) => o.schema !== null).map((o) => `${o.catalog}.${o.schema}`);
  const card = (key, title, purpose) => {
    const allowed = new Set(readable(model, key));
    const items = schemas.map((name) => {
      const ok = allowed.has(name);
      return `<li class="${ok ? "status-good" : "status-muted"}"><span class="icon" aria-hidden="true">${ok ? "✓" : "✕"}</span> <code>${escape(name)}</code> <span class="visually-hidden">${ok ? "readable" : "denied"}</span></li>`;
    }).join("");
    return `<div class="card role-card"><h2 class="${dom(key)} dom-dot">${title}</h2><p class="sub">${purpose}</p>
      <p class="role-count">${allowed.size} of ${schemas.length} schemas readable</p><ul class="role-list">${items}</ul></div>`;
  };
  return `<div class="roles">
    ${card("finance_engineers", "Finance engineers", "Build and debug Finance's pipeline: their own raw, silver, and gold, and Distribution's published interface.")}
    ${card("finance_analysts", "Finance analysts", "Read the month-end reporting tables and ask Genie about them.")}
  </div>`;
}

const FLOW_IDENTITIES = {
  platform: "Platform SP",
  distribution_deployer: "Distribution SP",
  finance_deployer: "Finance SP",
  finance_analysts: "Finance analysts",
};

function flowDiagram() {
  const touches = (stage) => ["owns", "delivers", "reads"].map((access) => {
    const schemas = stage.touches.filter((t) => t.access === access);
    if (!schemas.length) return "";
    return `<li><span class="access ${access}">${LEVELS[access]}</span>${schemas.map((t) =>
      `<code>${escape(t.schema.replace("kestrel_", "")).replace(/[._]/g, "$&<wbr>")}</code>`).join("")}</li>`;
  }).join("");
  const stages = FLOW.map((stage, index) => `
    <li class="flow-stage${stage.gate ? " gate" : ""}">
      <p class="flow-step">${index + 1}</p>
      <h2>${escape(stage.title)}</h2>
      <p class="flow-what">${escape(stage.what)}</p>
      <p class="flow-identity ${dom(stage.runsAs)}" title="Runs as">${escape(FLOW_IDENTITIES[stage.runsAs] ?? stage.runsAs)}</p>
      <ul class="flow-touches">${touches(stage)}</ul>
    </li>`).join("");
  return `<ol class="flow" aria-label="Data flow from source files to Genie, with the identity that runs each step">${stages}</ol>`;
}

function controlsDiagram() {
  const stages = CONTROLS.map((control, index) => `
    <li class="flow-stage${control.gate ? " gate" : ""}">
      <p class="flow-step">${index + 1} · ${escape(control.where)}</p>
      <h2>${escape(control.title)}</h2>
      <p class="flow-what">${escape(control.what)}</p>
      <p class="control-stops"><span class="icon" aria-hidden="true">✕</span> Stops: ${escape(control.stops)}</p>
    </li>`).join("");
  return `<div class="controls-path">
    <p class="controls-end">Rename in silver<br><code>freight_cost → freight_cost_usd</code></p>
    <ol class="flow controls" aria-label="The four controls a rename passes before Finance sees it">${stages}</ol>
    <p class="controls-end finance">Finance reads<br><code>shipments_v1</code>, unchanged</p>
  </div>`;
}

// From data/generated/defects.csv with the default seed (20251231); the
// silver check compares the pipeline's output with exactly these outcomes.
const DEFECTS = [
  ["Distribution", "ship_date as MM/DD/YYYY", 2862, "Recovered: parsed"],
  ["Distribution", "Freight as a string such as \"$1,234.50\"", 2746, "Recovered: cast to decimal"],
  ["Distribution", "ship_date as a local timestamp with an offset", 1626, "Recovered: converted to UTC first"],
  ["Distribution", "Stale earlier version of a shipment event", 1154, "Removed: latest event_time wins"],
  ["Distribution", "Exact replay of a shipment event", 1133, "Removed: deduplicated"],
  ["Distribution", "Zero or negative quantity", 563, "Quarantined: non_positive_quantity"],
  ["Finance", "SKU in lower case or padded", 1469, "Recovered: trimmed and upper-cased"],
];

function defectsDiagram() {
  const total = DEFECTS.reduce((sum, row) => sum + row[2], 0);
  return `
    <table class="defects">
      <thead><tr><th>Domain</th><th>Defect in the raw files</th><th class="num">Rows</th><th>Outcome in silver</th></tr></thead>
      <tbody>${DEFECTS.map(([domain, defect, rows, outcome]) => `
        <tr><td class="${dom(domain.toLowerCase())} dom-dot">${domain}</td><td>${escape(defect)}</td><td class="num">${rows.toLocaleString("en-US")}</td><td>${escape(outcome)}</td></tr>`).join("")}
      </tbody>
      <tfoot><tr><th colspan="2">Injected defects</th><td class="num">${total.toLocaleString("en-US")}</td>
        <td><span class="status-good"><span class="icon" aria-hidden="true">✓</span></span> 56,337 shipments and 563 quarantined rows match the specification</td></tr></tfoot>
    </table>`;
}

// Recorded by scripts/check_permissions.py as the Finance test user on ci;
// the user name is redacted by the script.
const DENIAL_CHECKS = [
  ["finance_analysts", "kestrel_finance.gold.month_end_margin", "allowed", ""],
  ["finance_analysts", "kestrel_distribution.shared.shipments_v1", "denied",
   "does not have USE CATALOG on Catalog 'kestrel_distribution'"],
  ["finance_engineers", "kestrel_distribution.shared.shipments_v1", "allowed", ""],
  ["finance_engineers", "kestrel_distribution.silver.shipments", "denied",
   "does not have USE SCHEMA on Schema 'kestrel_distribution.silver'"],
  ["finance_engineers", "kestrel_distribution.raw.shipment_events", "denied",
   "does not have USE SCHEMA on Schema 'kestrel_distribution.raw'"],
];

function denialDiagram() {
  return `
    <table class="denials" aria-label="Queries run as the Finance test user">
      <thead><tr><th>Test user's groups include</th><th>SELECT 1 FROM</th><th>Result</th></tr></thead>
      <tbody>${DENIAL_CHECKS.map(([group, object, result, error]) => `
        <tr><td class="${dom(group)} dom-dot"><code>${group}</code></td><td><code>${object}</code></td>
          <td class="${result === "allowed" ? "status-good" : "status-critical"}"><span class="icon" aria-hidden="true">${result === "allowed" ? "✓" : "✕"}</span> ${result === "allowed" ? "Allowed" : "Denied"}${error ? `<small>${escape(error)}</small>` : ""}</td></tr>`).join("")}
      </tbody>
    </table>
    <p class="note">All eight probes matched grants.yaml in both rounds (<code>scripts/check_permissions.py --target ci --genie</code>).</p>`;
}

// The data model: tables by owner, their grain, and the joins between them.
function modelDiagram() {
  const joined = new Set(MODEL.joins.flatMap((j) => [j.from, j.to].map((s) => `${s.table}.${s.column}`)));
  const card = (t) => `
    <div class="model-table ${t.owner}">
      <p class="model-name"><code>${escape(t.name.split(".").slice(1).join("."))}</code></p>
      <p class="model-grain">one row per <code>${escape(t.grain)}</code></p>
      <ul>${t.columns.map((c) => {
        const cls = [c.role === "key" ? "key" : "", joined.has(`${t.name}.${c.name}`) ? "joined" : ""].join(" ").trim();
        return `<li${cls ? ` class="${cls}"` : ""}><code>${escape(c.name)}</code></li>`;
      }).join("")}</ul>
      <small>${escape(t.note)}</small>
    </div>`;
  const group = (title, owner, prefix) => `
    <div class="model-group"><p class="model-head ${owner}">${title}</p>
      ${MODEL.tables.filter((t) => t.name.startsWith(prefix)).map(card).join("")}</div>`;
  const rules = `
    <div class="model-rules-box"><p class="model-head">Business rules</p>
      <dl class="model-rules">${MODEL.rules.map(([term, rule]) => `<dt>${escape(term)}</dt><dd>${escape(rule)}</dd>`).join("")}</dl>
      <small>Underlined columns are join keys. Joins are left joins that fail the update on a missing match.</small></div>`;
  return `
    <div class="model" role="img" aria-label="Data model. Distribution's silver shipments and warehouses feed the published view shipments_v1. Finance joins it to order lines on order_line_id, the only cross-domain join, then to products and customers, and builds the line-level margin table and the month-end report.">
      ${group("Distribution · silver", "distribution", "distribution.silver.")}
      <div class="model-group">${group("Published interface", "platform", "distribution.shared.")}${rules}</div>
      ${group("Finance · silver", "finance", "finance.silver.")}
      ${group("Finance · gold", "finance", "finance.gold.")}
    </div>`;
}

const DYNAMIC_DIAGRAMS = { dataModel: modelDiagram, ownership: ownershipDiagram, identities: identitiesDiagram, permissions: permissionsDiagram, roles: rolesDiagram, flow: flowDiagram, controls: controlsDiagram,
                           defects: defectsDiagram, denial: denialDiagram };

function renderDiagram(name) {
  if (!name) return "";
  return DYNAMIC_DIAGRAMS[name] ? DYNAMIC_DIAGRAMS[name](state.grants) : DIAGRAMS[name];
}

function renderActions(actions) {
  // Terminal actions need the live server on this machine; a read-only copy shows links only.
  const shown = (actions ?? []).filter((action) => action.href || !state.health.read_only);
  if (!shown.length) return "";
  const buttons = shown.map((action) => action.href
    ? `<a class="slide-action" href="${escape(action.href)}" target="_blank" rel="noopener">${escape(action.label)} ↗</a>`
    : `<button type="button" class="slide-action" data-terminal="${escape(action.terminal)}">${escape(action.label)}</button>`).join("");
  return `<div class="slide-actions">${buttons}</div>
    <p class="slide-action-status" aria-live="polite"></p>`;
}

function renderSlide(frame) {
  const titleSlide = frame.id === "title" ? " title-slide" : "";
  return `
    <section class="frame slide${titleSlide}">
      <p class="kicker">${escape(frame.kicker)}</p>
      <h1>${escape(frame.title)}</h1>
      ${frame.lead ? `<p class="lead">${escape(frame.lead)}</p>` : ""}
      ${renderDiagram(frame.diagram)}
      ${renderPoints(frame.points)}
      ${renderActions(frame.actions)}
      ${frame.upcoming ? `<span class="upcoming-badge">In progress</span>` : ""}
    </section>`;
}

function renderEvent(frame) {
  return `
    <section class="frame event">
      <p class="kicker">${escape(frame.kicker)}</p>
      <p class="event-date">${formatDate(frame.date)}</p>
      <h1>${escape(frame.title)}</h1>
      <p class="lead">${escape(frame.body)}</p>
      <div class="release" aria-label="Column renamed"><del>freight_cost</del> → <span>freight_cost_usd</span></div>
    </section>`;
}

function renderMissing(frame) {
  const act = ACTS.find((a) => a.id === frame.act)?.label ?? "";
  return `
    <section class="frame">
      <p class="kicker">${escape(act)} · Not recorded</p>
      <h1>${escape(frame.title)}</h1>
      <p class="lead"><code>${escape(frame.body)}</code></p>
    </section>`;
}

function figuresTable(values, emphasise) {
  const rows = [
    ["Revenue", values.revenue],
    ["COGS", values.cogs],
    ["Freight", values.freight, "freight"],
    ["Gross margin", values.gross_margin, "gross_margin"],
  ];
  return `<table class="figures">${rows.map(([label, value, key]) => `
    <tr class="${emphasise.includes(key) ? "emphasis" : ""}"><th scope="row">${label}</th><td>${formatUsd(value)}</td></tr>`).join("")}
  </table>`;
}

function stopCaption(frame) {
  const { stop } = frame;
  if (stop.date <= "2025-11-30") return "November closes. The month-end report matches the carrier invoices to the cent.";
  if (frame.discovery) return "A carrier invoice reconciliation finds December freight missing from the margin report.";
  const day = Number(stop.date.slice(8));
  return `Day ${day} of loader v2. Every load succeeded and the report refreshed on time.`;
}

function renderLedger(stop) {
  const rows = stop.months.map((m) => {
    const ok = m.matches;
    return `<tr>
      <td>${escape(m.month)}</td>
      <td>${formatUsd(m.reported.revenue)}</td>
      <td>${formatUsd(m.reported.freight)}</td>
      <td>${formatUsd(m.reference.freight)}</td>
      <td>${formatUsd(m.reported.gross_margin)}</td>
      <td class="status ${ok ? "status-good" : "status-critical"}"><span class="icon" aria-hidden="true">${ok ? "✓" : "✕"}</span> ${ok ? "Matches" : "Differs"}</td>
    </tr>`;
  }).join("");
  return `
    <details class="ledger">
      <summary>All ${stop.months.length} months of the report against the reference</summary>
      <table>
        <thead><tr><th>Month</th><th>Revenue</th><th>Freight (report)</th><th>Freight (invoices)</th><th>Gross margin (report)</th><th>Check</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </details>`;
}

function renderStop(frame) {
  const { stop } = frame;
  const current = stop.months[stop.months.length - 1];
  const head = stop.headline;
  const silent = stop.status !== "matches";
  const kicker = stop.date <= "2025-11-30" ? "Act 1 · Before" : frame.discovery ? "Act 2 · Discovery" : "Act 2 · Incident";
  const monthName = formatDate(`${current.month}-01`).split(", ")[1].split(" ")[0];
  const banner = frame.discovery
    ? `<p class="banner">Nine days unnoticed. December freight of ${formatUsd(head.reference_freight)} is missing, and gross margin is overstated by ${formatUsd(head.margin_overstatement)}.</p>`
    : "";
  const truthTitle = frame.noticed ? "What actually happened" : "What actually happened (nobody checks yet)";
  const chart = renderFreightChart(freightSeries(frame.history, "2025-12"), { width: 520, height: 260 });
  const links = [
    stop.run_url ? `<a href="${escape(stop.run_url)}" target="_blank" rel="noopener">Delivery run in Databricks ↗</a>` : "",
    stop.evidence?.commit ? `commit <code>${escape(stop.evidence.commit)}</code>` : "",
    stop.evidence?.finished_at ? `checked ${escape(stop.evidence.finished_at)}` : "",
  ].filter(Boolean).join(" · ");

  return `
    <section class="frame stop">
      <p class="kicker">${kicker}</p>
      <div class="stop-header">
        <div>
          <p class="clock">${formatDate(stop.date)}</p>
          <p class="caption">${stopCaption(frame)}</p>
        </div>
        ${stop.loader ? `<span class="loader-tag">Distribution loader ${escape(stop.loader)}</span>` : ""}
      </div>
      ${banner}
      <div class="stop-grid">
        <div class="card">
          <h2 class="dom dom-finance dom-dot">What Finance sees</h2>
          <p class="sub">Month-end report, ${monthName} to date</p>
          ${figuresTable(current.reported, silent ? ["freight", "gross_margin"] : [])}
          <p class="status-line status-good"><span class="icon" aria-hidden="true">✓</span> All loads succeeded · ${head.errors_raised} errors raised</p>
        </div>
        <div class="card ${frame.noticed ? "" : "hidden-truth"}">
          <h2>${truthTitle}</h2>
          <p class="sub">Reference answer from the ground truth; freight equals the carrier invoices</p>
          ${figuresTable(current.reference, silent ? ["freight", "gross_margin"] : [])}
          <div class="gap-tile">
            <div class="value">${formatSignedUsd(head.margin_overstatement)}</div>
            <div class="label">Gross margin overstated in the report</div>
          </div>
        </div>
        <div class="card chart-card">
          <h2>December freight to date</h2>
          <p class="legend"><span class="swatch-1">Carrier invoices</span><span class="swatch-2">Finance report</span></p>
          ${chart}
        </div>
      </div>
      ${renderLedger(stop)}
      ${links ? `<p class="evidence">${links}</p>` : ""}
    </section>`;
}

const REPO = "https://github.com/zijianwang90/arctiq-mission";

function renderPullRequest(frame) {
  const blocked = frame.outcome === "blocked";
  const checks = frame.checks.map(([name, result]) => {
    const ok = result.startsWith("pass");
    const detail = result.includes(":") ? result.slice(result.indexOf(":") + 1).trim() : "";
    return `<li class="${ok ? "status-good" : "status-critical"}"><span class="icon" aria-hidden="true">${ok ? "✓" : "✕"}</span> <strong>${escape(name)}</strong>${detail ? ` <span class="check-detail">${escape(detail)}</span>` : ""}</li>`;
  }).join("");
  return `
    <section class="frame pull-request">
      <p class="kicker">${escape(frame.kicker)}</p>
      <h1>${escape(frame.title)}</h1>
      <p class="lead">${escape(frame.body)}</p>
      <div class="card pr-card">
        <p class="pr-head"><a href="${REPO}/pull/${frame.number}" target="_blank" rel="noopener">Pull request #${frame.number} ↗</a>
          <span class="pr-state ${blocked ? "blocked" : "merged"}">${blocked ? "Merge blocked" : "Merged"}</span></p>
        <ul class="checks">${checks}</ul>
      </div>
    </section>`;
}

function renderPlatformStop(frame) {
  const { stop, legacy } = frame;
  const current = stop.months[stop.months.length - 1];
  const matches = stop.status === "matches";
  const close = stop.date.endsWith("-12-31");
  const kicker = stop.date <= "2025-11-30" ? "Act 3 · Same history, new platform"
    : close ? "Act 4 · December close" : "Act 4 · The discovery date, on the new platform";
  const caption = stop.date <= "2025-11-30"
    ? "January to November loaded into the new platform. Every month-end report matches the reference."
    : close ? "December closes on the new platform with every month matching the reference."
      : "The day the legacy report was found wrong. On the new platform, December freight is in the report.";
  const legacyCard = legacy ? `
    <div class="card">
      <h2>Legacy report on the same date</h2>
      <p class="sub">Loader v2, nine days after the rename</p>
      ${figuresTable(legacy.months[legacy.months.length - 1].reported, ["freight", "gross_margin"])}
      <div class="gap-tile"><div class="value">${formatSignedUsd(legacy.headline.margin_overstatement)}</div>
        <div class="label">Gross margin overstated in the legacy report</div></div>
    </div>` : "";
  const months = stop.months.filter((m) => m.matches).length;
  return `
    <section class="frame stop">
      <p class="kicker">${kicker}</p>
      <div class="stop-header"><div>
        <p class="clock">${formatDate(stop.date)}</p>
        <p class="caption">${caption}</p>
      </div><span class="loader-tag">New platform</span></div>
      <div class="stop-grid">
        <div class="card">
          <h2 class="dom dom-finance dom-dot">What Finance sees</h2>
          <p class="sub">gold.month_end_margin, ${escape(current.month)} to date</p>
          ${figuresTable(current.reported, [])}
          <p class="status-line ${matches ? "status-good" : "status-critical"}"><span class="icon" aria-hidden="true">${matches ? "✓" : "✕"}</span> ${months} of ${stop.months.length} months match the reference</p>
        </div>
        <div class="card">
          <h2>Reference answer</h2>
          <p class="sub">From the ground truth; freight equals the carrier invoices</p>
          ${figuresTable(current.reference, [])}
          <div class="gap-tile"><div class="value">${formatSignedUsd(stop.headline.margin_overstatement)}</div>
            <div class="label">Difference in gross margin</div></div>
        </div>
        ${legacyCard}
      </div>
      ${renderLedger(stop)}
      ${stop.evidence?.commit ? `<p class="evidence">commit <code>${escape(stop.evidence.commit)}</code> · checked ${escape(stop.evidence.finished_at ?? "")}</p>` : ""}
    </section>`;
}

function attemptMarks(attempts) {
  return attempts.map((a) => `<span class="${a.passed ? "status-good" : "status-critical"}"><span class="icon" aria-hidden="true">${a.passed ? "✓" : "✕"}</span><span class="visually-hidden">${a.passed ? "matched" : "wrong"}</span></span>`).join(" ");
}

const plain = (text) => String(text ?? "").replace(/\*\*/g, "");

function renderGenie(frame) {
  const { results } = frame;
  const rows = results.questions.map((q) => `
    <tr>
      <td>${escape(q.question)}</td>
      <td class="num">${escape(formatExpected(q.expected))}</td>
      <td class="answer">${escape(plain(q.attempts[0]?.text))}
        <details><summary>Genie's SQL</summary><pre>${escape(q.attempts[0]?.sql)}</pre></details></td>
      <td class="marks">${attemptMarks(q.attempts)}</td>
    </tr>`).join("");
  return `
    <section class="frame genie">
      <p class="kicker">Act 5 · Finance questions</p>
      <h1>${results.passed} of ${results.asked} answers match the reference</h1>
      <p class="lead">Ten questions in plain English, each asked twice in a new conversation. Recorded ${escape(results.finished_at ?? "")} on ${escape(results.target ?? "")}.</p>
      <table class="genie-table">
        <thead><tr><th>Question</th><th class="num">Reference</th><th>Genie's answer (first attempt)</th><th>Checks</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
    </section>`;
}

function renderGenieControl(frame) {
  const { results, control } = frame;
  const wrong = control.questions.filter((q) => q.attempts.some((a) => !a.passed));
  const items = wrong.map((q) => {
    const failed = q.attempts.find((a) => !a.passed);
    return `<li><strong>${escape(q.question)}</strong> Reference ${escape(formatExpected(q.expected))}.
      <span class="answer">Genie: “${escape(plain(failed.text))}”</span></li>`;
  }).join("");
  const tile = (title, r) => `<div class="score"><div class="value">${r.passed} / ${r.asked}</div><div class="label">${title}</div></div>`;
  return `
    <section class="frame genie">
      <p class="kicker">Act 5 · What the guidance is worth</p>
      <h1>Without definitions, Genie is confidently wrong</h1>
      <p class="lead">The same tables in a space with no instructions or example queries. Every wrong answer ran without an error.</p>
      <div class="scores">${tile("With instructions and trusted queries", results)}${tile("Control, no guidance", control)}</div>
      <ul class="control-failures">${items}</ul>
    </section>`;
}

const RENDERERS = { slide: renderSlide, event: renderEvent, stop: renderStop, missing: renderMissing,
                    pullRequest: renderPullRequest, platformStop: renderPlatformStop,
                    genie: renderGenie, genieControl: renderGenieControl };

function renderActs(frame) {
  $("acts").innerHTML = ACTS.map((act) => {
    const current = act.id === frame.act ? ' aria-current="step"' : "";
    return `<button type="button" data-act="${act.id}" class="${act.ready ? "" : "upcoming"}"${current}>${escape(act.label)}</button>`;
  }).join("");
}

function show(index, { focus = false } = {}) {
  state.index = Math.max(0, Math.min(index, state.frames.length - 1));
  const frame = state.frames[state.index];
  $("stage").innerHTML = RENDERERS[frame.kind](frame);
  $("stage").scrollTop = 0;
  renderActs(frame);
  $("position").textContent = `${state.index + 1} / ${state.frames.length}`;
  $("prev").disabled = state.index === 0;
  $("next").disabled = state.index === state.frames.length - 1;
  history.replaceState(null, "", `#${frame.id}`);
  syncNotes();
  if (focus) $("stage").focus();
}

// Speaker notes (independent popup window) ---------------------------------

function frameLabel(frame) {
  if (!frame) return "";
  if (frame.title) return frame.title;
  if (frame.stop) return `${frame.kind === "platformStop" ? "New platform" : "Legacy"} report, ${formatDate(frame.stop.date)}`;
  if (frame.kind === "genie") return "Genie results";
  if (frame.kind === "genieControl") return "Genie without guidance";
  return frame.id;
}

function syncNotes() {
  if (!state.frames.length) return;
  const payload = buildNotesPayload(state.frames, state.index, notesFor, frameLabel);
  try { localStorage.setItem(NOTES_STATE_KEY, JSON.stringify(payload)); } catch { /* private mode */ }
  if (notesChannel) notesChannel.postMessage(payload);
}

function setNotesButton(open) {
  $("notes-toggle").setAttribute("aria-pressed", String(open));
}

function toggleNotesWindow() {
  if (state.notesWin && !state.notesWin.closed) {
    state.notesWin.close();
    state.notesWin = null;
    setNotesButton(false);
    return;
  }
  syncNotes();
  const win = window.open(
    "notes.html",
    "kestrel-speaker-notes",
    "popup=yes,width=780,height=640,resizable=yes,scrollbars=yes",
  );
  if (!win) {
    $("notes-toggle").title = "Popup blocked — allow popups for this site to open speaker notes";
    setNotesButton(false);
    return;
  }
  $("notes-toggle").title = "";
  state.notesWin = win;
  setNotesButton(true);
  win.focus();
}

function setUpNotesChannel() {
  if (!notesChannel) return;
  notesChannel.addEventListener("message", (event) => {
    const msg = event.data;
    if (!msg?.type) return;
    if (msg.type === "ready") {
      setNotesButton(true);
      syncNotes();
    } else if (msg.type === "closed") {
      state.notesWin = null;
      setNotesButton(false);
    } else if (msg.type === "navigate") {
      show(state.index + (msg.delta ?? 0));
    } else if (msg.type === "goto") {
      show(msg.index < 0 ? state.frames.length - 1 : msg.index);
    }
  });
}

async function openTerminal(button) {
  const status = $("stage").querySelector(".slide-action-status");
  button.disabled = true;
  status.textContent = "Opening Ghostty…";
  try {
    const response = await fetch(`api/terminal/${encodeURIComponent(button.dataset.terminal)}`,
                                 { method: "POST" });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`);
    status.textContent = `Opened in Ghostty: ${body.command}`;
  } catch (error) {
    status.textContent = `Could not open Ghostty: ${error.message}`;
  } finally {
    button.disabled = false;
  }
}

function indexOfHash() {
  const id = decodeURIComponent(location.hash.slice(1));
  const index = state.frames.findIndex((frame) => frame.id === id);
  return index >= 0 ? index : 0;
}

async function refresh() {
  const currentId = state.frames[state.index]?.id;
  state.frames = await loadFrames();
  const index = state.frames.findIndex((frame) => frame.id === currentId);
  show(index >= 0 ? index : indexOfHash());
}

// Operator -----------------------------------------------------------------

async function runAction(name, params, log) {
  const response = await fetch(`api/actions/${name}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.detail ?? `HTTP ${response.status}`);
  for (;;) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    const status = await getJson(`api/actions/${body.id}`);
    log(status);
    if (status.state !== "running") {
      if (status.state !== "succeeded") throw new Error(`${name} failed`);
      return status;
    }
  }
}

function setUpOperator() {
  if (state.health.read_only) return;
  const panel = $("operator");
  const toggle = $("operator-toggle");
  const form = $("operator-form");
  const statusLine = $("operator-status");
  const logBox = $("operator-log");
  toggle.hidden = false;
  toggle.addEventListener("click", () => { panel.hidden = !panel.hidden; });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    const action = event.submitter?.value ?? "advance_and_check";
    const buttons = form.querySelectorAll("button");
    buttons.forEach((button) => { button.disabled = true; });
    const log = (status) => {
      statusLine.textContent = `${status.action}: ${status.state}`;
      logBox.textContent = status.output;
    };
    try {
      if (action === "advance_and_check") {
        statusLine.textContent = "advance_clock: starting";
        await runAction("advance_clock", data, log);
      }
      if (data.system !== "platform") {
        statusLine.textContent = "check_report: starting";
        await runAction("check_report", { through: data.through }, log);
      }
      statusLine.textContent = "Done. Timeline refreshed.";
      await refresh();
    } catch (error) {
      statusLine.textContent = `Stopped: ${error.message}`;
    } finally {
      buttons.forEach((button) => { button.disabled = false; });
    }
  });
}

// Start --------------------------------------------------------------------

async function main() {
  state.health = (await loadHealth()) ?? { read_only: true };
  const mode = $("mode");
  const label = modeLabel(state.health);
  mode.textContent = label.text;
  mode.classList.toggle("live", label.live);

  state.grants = await loadGrants();
  state.frames = await loadFrames();
  show(indexOfHash());

  $("prev").addEventListener("click", () => show(state.index - 1));
  $("next").addEventListener("click", () => show(state.index + 1));
  $("acts").addEventListener("click", (event) => {
    const act = event.target.closest("button")?.dataset.act;
    if (act) show(state.frames.findIndex((frame) => frame.act === act), { focus: true });
  });
  document.addEventListener("keydown", (event) => {
    if (event.target.closest("input, select, textarea, summary")) return;
    if (["ArrowRight", "PageDown", " "].includes(event.key)) { event.preventDefault(); show(state.index + 1); }
    if (["ArrowLeft", "PageUp"].includes(event.key)) { event.preventDefault(); show(state.index - 1); }
    if (event.key === "Home") show(0);
    if (event.key === "End") show(state.frames.length - 1);
    if (event.key === "n" || event.key === "N") toggleNotesWindow();
  });
  window.addEventListener("hashchange", () => show(indexOfHash()));
  $("notes-toggle").addEventListener("click", toggleNotesWindow);
  $("stage").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-terminal]");
    if (button) openTerminal(button);
  });
  setUpNotesChannel();
  setUpOperator();
}

main();
