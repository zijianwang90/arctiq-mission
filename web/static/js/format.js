// Formatting that does not depend on the viewer's locale or time zone, so the
// page reads the same on every laptop and in every screenshot.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MINUS = "−";

function group(digits) {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

// Amounts arrive as decimal strings ("39308.06") and are formatted as text,
// never through floating point, so cents are exact.
export function formatUsd(value) {
  if (value === null || value === undefined) return "—";
  const text = String(value);
  const negative = text.startsWith("-");
  const [whole, fraction = ""] = text.replace("-", "").split(".");
  const cents = (fraction + "00").slice(0, 2);
  const isZero = /^0*$/.test(whole) && cents === "00";
  return `${negative && !isZero ? MINUS : ""}$${group(String(Number(whole)))}.${cents}`;
}

export function formatSignedUsd(value) {
  const formatted = formatUsd(value);
  if (formatted.startsWith(MINUS) || formatted === "$0.00" || formatted === "—") {
    return formatted;
  }
  return `+${formatted}`;
}

export function formatDate(iso, { short = false } = {}) {
  const [year, month, day] = iso.split("-").map(Number);
  const weekday = WEEKDAYS[new Date(Date.UTC(year, month - 1, day)).getUTCDay()];
  if (short) return `${MONTHS[month - 1]} ${day}`;
  return `${weekday}, ${MONTHS[month - 1]} ${day}, ${year}`;
}
