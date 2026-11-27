/**
 * Display formatting utilities for Indian currency (₹ with en-IN grouping),
 * clean quantity/unit labels, and friendly stock-shortage errors.
 * Pure presentation helpers — never alter backend calculations.
 */

const inrFormatter = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const rateFormatter = new Intl.NumberFormat("en-IN", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 3,
});

function formatCurrencyWith(
  formatter: Intl.NumberFormat,
  value: string | number | null | undefined
): string {
  if (value === null || value === undefined || value === "") return "₹0.00";
  const num = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(num)) return `₹${value}`;
  return `₹${formatter.format(num)}`;
}

export function formatINR(value: string | number | null | undefined): string {
  return formatCurrencyWith(inrFormatter, value);
}

/** Formats unit-rate / avg-rate / unit-cost values keeping up to 3 decimals (e.g. ₹43.125, ₹45.00). */
export function formatRate(value: string | number | null | undefined): string {
  return formatCurrencyWith(rateFormatter, value);
}

export function normalizeUnit(unit?: string): string {
  if (!unit) return "";
  if (unit.toLowerCase() === "l") return "L";
  return unit;
}

export function formatQty(value: string | number | null | undefined, unit?: string): string {
  if (value === null || value === undefined || value === "") return unit ? `0 ${normalizeUnit(unit)}` : "0";
  const raw = String(value).trim();
  const num = Number(raw);
  if (!Number.isFinite(num)) return unit ? `${raw} ${normalizeUnit(unit)}` : raw;
  const cleaned = Number.isInteger(num)
    ? String(num)
    : raw.replace(/(\.\d*?[1-9])0+$/, "$1").replace(/\.0+$/, "");
  return unit ? `${cleaned} ${normalizeUnit(unit)}` : cleaned;
}

export function formatError(err: unknown, fallback = "Something went wrong"): string {
  const msg = err instanceof Error ? err.message : fallback;
  const match = msg.match(/Insufficient stock for '([^']+)':.*short by ([0-9.]+)/i);
  if (match) {
    return `Not enough stock (${match[1]}): short ${formatQty(match[2])} packets`;
  }
  return msg;
}

export function statusBadgeClass(status: string): string {
  switch (status.toUpperCase()) {
    case "APPROVED":
    case "INVOICED":
    case "DISPATCHED":
    case "POSTED":
    case "COMPLETED":
    case "OK":
    case "SYNCED":
      return "badge badge-ok";
    case "SUBMITTED":
    case "PARTIAL":
    case "HOLD":
    case "PARTIALLY_CREDITED":
    case "QUEUED":
      return "badge badge-warn";
    case "REJECTED":
    case "CREDITED":
    case "FLAGGED":
    case "MISMATCH":
      return "badge badge-danger";
    default:
      return "badge badge-neutral";
  }
}
