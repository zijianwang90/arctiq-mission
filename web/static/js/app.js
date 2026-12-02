// Wires the frames to the page: navigation, rendering, and operator actions.

import { freightSeries, renderFreightChart } from "./chart.js";
import { FLOW } from "./flow.js";
import { formatDate, formatSignedUsd, formatUsd } from "./format.js";
import { modeLabel } from "./mode.js";
import { accessMatrix, readable } from "./permissions.js";
import { ACTS, buildFrames } from "./story.js";

const $ = (id) => document.getElementById(id);
const escape = (text) => String(text ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;")
  .replace(/>/g, "&gt;").replace(/"/g, "&quot;");

const state = { frames: [], index: 0, health: { read_only: true, target: "replay" }, grants: null };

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

async function loadTimeline() {
  try {
    return await getJson("api/timeline/legacy");
  } catch {
    // A static copy of the page ships the recorded timeline as a file.
    return getJson("data/timeline-legacy.json").catch(() => ({ stops: [] }));
  }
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
      <div class="box"><strong>Distribution loader</strong><small>appends shipment events</small></div>
      <div class="arrow">writes →</div>
      <div class="box shared"><strong>kestrel_legacy.shared_db</strong><small>shipments · order_lines · products · warehouses</small></div>
      <div class="arrow">← writes</div>
      <div class="box"><strong>Finance loader</strong><small>appends order lines</small></div>
      <div class="box wide"><strong>month_end_report</strong><small>reads Distribution's shipments table directly</small></div>
    </div>`,
  platform: `
    <div class="diagram platform" role="img" aria-label="Distribution publishes shared.shipments_v1; Finance reads only that view; the platform team provides catalogs, grants, contracts and deployment">
      <div class="box"><strong>kestrel_distribution</strong><small>raw → silver → <code>shared.shipments_v1</code></small></div>
      <div class="arrow">published view →</div>
      <div class="box"><strong>kestrel_finance</strong><small>raw → silver → gold month-end margin</small></div>
      <div class="box wide"><strong>Central platform</strong><small>catalogs and grants · contract checks · CI/CD · deterministic rebuild</small></div>
    </div>`,
};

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
  return `<th scope="col" title="${escape(principal.name)} (${kind})"><span>${escape(name)}</span><small>${escape(role)}</small></th>`;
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
    return `<div class="card role-card"><h2>${title}</h2><p class="sub">${purpose}</p>
      <p class="role-count">${allowed.size} of ${schemas.length} schemas readable</p><ul class="role-list">${items}</ul></div>`;
  };
  return `<div class="roles">
    ${card("finance_engineers", "Finance engineers", "Build and debug Finance's pipeline: their own raw, silver, and gold, and Distribution's published interface.")}
    ${card("finance_analysts", "Finance analysts", "Read the month-end reporting tables and ask Genie about them.")}
  </div>`;
}

function flowDiagram() {
  const label = (key) => (PRINCIPAL_LABELS[key] ?? [key, ""]).join(" ");
  const stages = FLOW.map((stage, index) => `
    <li class="flow-stage${stage.gate ? " gate" : ""}">
      <p class="flow-step">Step ${index + 1}</p>
      <h2>${escape(stage.title)}</h2>
      <p class="flow-what">${escape(stage.what)}</p>
      <p class="flow-identity">Runs as <strong>${escape(label(stage.runsAs))}</strong></p>
      <ul class="flow-touches">${stage.touches.map((t) => `
        <li><span class="access ${t.access}">${LEVELS[t.access]}</span> <code>${escape(t.schema.replace("kestrel_", ""))}</code></li>`).join("")}
      </ul>
    </li>`).join("");
  return `<ol class="flow" aria-label="Data flow from source files to Genie, with the identity that runs each step">${stages}</ol>`;
}

const DYNAMIC_DIAGRAMS = { permissions: permissionsDiagram, roles: rolesDiagram, flow: flowDiagram };

function renderDiagram(name) {
  if (!name) return "";
  return DYNAMIC_DIAGRAMS[name] ? DYNAMIC_DIAGRAMS[name](state.grants) : DIAGRAMS[name];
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
  return `
    <section class="frame">
      <p class="kicker">Act 1 · Before</p>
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
          <h2>What Finance sees</h2>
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

const RENDERERS = { slide: renderSlide, event: renderEvent, stop: renderStop, missing: renderMissing };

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
  if (focus) $("stage").focus();
}

function indexOfHash() {
  const id = decodeURIComponent(location.hash.slice(1));
  const index = state.frames.findIndex((frame) => frame.id === id);
  return index >= 0 ? index : 0;
}

async function refresh() {
  const currentId = state.frames[state.index]?.id;
  state.frames = buildFrames(await loadTimeline());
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
  state.frames = buildFrames(await loadTimeline());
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
  });
  window.addEventListener("hashchange", () => show(indexOfHash()));
  setUpOperator();
}

main();
