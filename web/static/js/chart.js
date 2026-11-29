// December freight to date: carrier invoices (the reference) against what the
// Finance report shows. Rendered as an SVG string so it can be tested without
// a browser. Colours come from CSS custom properties on the page.

import { formatDate, formatUsd } from "./format.js";

export function scale([d0, d1], [r0, r1]) {
  const span = d1 - d0;
  return (value) => (span === 0 ? r0 : r0 + ((value - d0) / span) * (r1 - r0));
}

export function freightSeries(history, month) {
  return history
    .filter((stop) => stop.current_month <= month)
    .map((stop) => {
      if (stop.current_month < month) {
        return { date: stop.date, reference: 0, reported: 0, reportedMissing: false };
      }
      const reported = stop.headline.reported_freight;
      return {
        date: stop.date,
        reference: Number(stop.headline.reference_freight),
        reported: reported === null ? 0 : Number(reported),
        reportedMissing: reported === null,
      };
    });
}

function dayNumber(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d) / 86_400_000;
}

function compactUsd(value) {
  if (value >= 1000) return `$${Math.round(value / 1000)}k`;
  return `$${Math.round(value)}`;
}

function niceMax(value) {
  if (value <= 0) return 1000;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * magnitude >= value / 4) * magnitude;
  return Math.ceil(value / step) * step;
}

const escape = (text) => String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;");

export function renderFreightChart(series, { width, height }) {
  const title = "December freight to date: carrier invoices compared with the Finance report";
  const open = `<svg class="freight-chart" viewBox="0 0 ${width} ${height}" role="img" aria-labelledby="freight-chart-title"><title id="freight-chart-title">${title}</title>`;
  if (series.length === 0) {
    return `${open}<text class="empty" x="${width / 2}" y="${height / 2}" text-anchor="middle">No December data yet</text></svg>`;
  }

  const margin = { top: 16, right: 132, bottom: 32, left: 52 };
  const days = series.map((p) => dayNumber(p.date));
  const top = niceMax(Math.max(...series.map((p) => Math.max(p.reference, p.reported))));
  const x = scale([days[0], Math.max(days[days.length - 1], days[0] + 1)],
    [margin.left, width - margin.right]);
  const yRaw = scale([0, top], [height - margin.bottom, margin.top]);
  const y = (value) => Math.round(yRaw(value) * 10) / 10;

  const parts = [open];
  for (const tick of [0, top / 2, top]) {
    parts.push(`<line class="grid" x1="${margin.left}" x2="${width - margin.right}" y1="${y(tick)}" y2="${y(tick)}"/>`);
    parts.push(`<text class="axis" x="${margin.left - 8}" y="${y(tick) + 4}" text-anchor="end">${compactUsd(tick)}</text>`);
  }
  series.forEach((p, i) => {
    parts.push(`<text class="axis" x="${x(days[i])}" y="${height - 10}" text-anchor="middle">${formatDate(p.date, { short: true })}</text>`);
  });

  const lines = [
    { key: "reference", css: "series-1", label: "Carrier invoices" },
    { key: "reported", css: "series-2", label: "Finance report" },
  ];
  for (const line of lines) {
    const points = series.map((p, i) => `${x(days[i]).toFixed(1)},${y(p[line.key]).toFixed(1)}`);
    parts.push(`<polyline class="series-line ${line.css}" points="${points.join(" ")}"/>`);
  }
  for (const line of lines) {
    series.forEach((p, i) => {
      const value = line.key === "reported" && p.reportedMissing
        ? "blank in the report"
        : formatUsd(p[line.key].toFixed(2));
      parts.push(`<g class="point"><circle class="hit" cx="${x(days[i])}" cy="${y(p[line.key])}" r="12"/><circle class="marker ${line.css}" cx="${x(days[i])}" cy="${y(p[line.key])}" r="4"/><title>${escape(`${line.label}, ${formatDate(p.date, { short: true })}: ${value}`)}</title></g>`);
    });
  }

  const last = series[series.length - 1];
  const lastX = x(days[days.length - 1]);
  parts.push(`<text class="direct-label" x="${lastX + 10}" y="${y(last.reference) + 4}">Carrier invoices</text>`);
  parts.push(`<text class="direct-label" x="${lastX + 10}" y="${y(last.reported) + 4}">Finance report</text>`);
  const gap = last.reference - last.reported;
  if (gap > 0) {
    const mid = (y(last.reference) + y(last.reported)) / 2;
    parts.push(`<line class="gap" x1="${lastX}" x2="${lastX}" y1="${y(last.reference)}" y2="${y(last.reported)}"/>`);
    parts.push(`<text class="gap-label" x="${lastX + 10}" y="${mid + 4}">Gap ${formatUsd(gap.toFixed(2))}</text>`);
  }
  parts.push("</svg>");
  return parts.join("");
}
