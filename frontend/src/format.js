// Display helpers. Money is always stored as kobo; dates are shown in Lagos time.
const TZ = "Africa/Lagos";

export function naira(kobo, { compact = false } = {}) {
  const value = (kobo || 0) / 100;
  if (compact && Math.abs(value) >= 1000) {
    return "₦" + new Intl.NumberFormat("en-NG", { notation: "compact", maximumFractionDigits: 1 }).format(value);
  }
  return "₦" + value.toLocaleString("en-NG", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
}

export function shortDate(iso) {
  if (!iso) return "";
  return new Intl.DateTimeFormat("en-NG", { timeZone: TZ, day: "numeric", month: "short", year: "numeric" }).format(new Date(iso));
}

// "2026-12-25" (a calendar date, no time) -> "Dec 25, 2026"
export function calendarDate(yyyyMmDd) {
  if (!yyyyMmDd) return null;
  const [y, m, d] = yyyyMmDd.split("-").map(Number);
  return new Intl.DateTimeFormat("en-US", { timeZone: "UTC", month: "short", day: "numeric", year: "numeric" })
    .format(new Date(Date.UTC(y, m - 1, d)));
}

export function greeting(now = new Date()) {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { timeZone: TZ, hour: "numeric", hourCycle: "h23" }).format(now));
  if (hour < 12) return "Good Morning";
  if (hour < 17) return "Good Afternoon";
  return "Good Evening";
}

export function longToday(now = new Date()) {
  return new Intl.DateTimeFormat("en-NG", { timeZone: TZ, weekday: "long", day: "numeric", month: "long", year: "numeric" }).format(now);
}

export function maskAccount(number) {
  return number ? "*****" + String(number).slice(-4) : "";
}

const TYPE_LABELS = {
  salary_in: "Salary received",
  bank_deposit: "Bank deposit",
  wallet_funding: "Wallet funding",
  wallet_allocation: "Wallet allocation",
  beneficiary_transfer: "Beneficiary transfer",
  wallet_to_salary: "Wallet to salary",
  reversal: "Reversal",
};
export const typeLabel = (type) => TYPE_LABELS[type] || type;

// "80,000" or "80000.50" (naira typed by the user) -> 8000000 kobo, or null if invalid
export function toKobo(text) {
  const clean = String(text ?? "").replace(/[,\s₦]/g, "");
  if (!/^\d+(\.\d{1,2})?$/.test(clean)) return null;
  return Math.round(Number(clean) * 100);
}

// kobo -> "80000" for putting back into an input box
export const koboToInput = (kobo) => (kobo == null ? "" : String(kobo / 100));

// basis points -> "20%" and "20" -> 2000
export const bpToPercent = (bp) => `${(bp / 100).toLocaleString("en-NG", { maximumFractionDigits: 2 })}%`;
export function percentToBp(text) {
  const n = Number(String(text).replace("%", "").trim());
  if (!Number.isFinite(n) || n <= 0 || n > 100) return null;
  return Math.round(n * 100);
}

// How a rule's amount reads: "₦80,000" or "20% of salary"
export const ruleAmount = (rule) => (rule.method === "fixed" ? naira(rule.value) : `${bpToPercent(rule.value)} of salary`);
