import { staffView } from "./staff.js";
import { onboarding } from "./onboarding.js";
import { ledgerPage, entry } from "./ledger.js";
import { moneyApi } from "./money.js";
// Every request to the PaySplit API goes through here.
const API_URL = ""; // Vite and Cloudflare Pages both proxy /api on the same origin.
const KEY = "paysplit_session";

// "Remember me" ticked -> localStorage (survives closing the browser)
// not ticked           -> sessionStorage (cleared when the browser closes)
function readSession() {
  const raw = localStorage.getItem(KEY) || sessionStorage.getItem(KEY);
  return raw ? JSON.parse(raw) : null;
}

// Was "Remember me" ticked at login? (the session lives in localStorage)
export const isRemembered = () => localStorage.getItem(KEY) !== null;

export function hasSession() {
  return readSession() !== null;
}

export function saveSession({ accessToken, refreshToken }, remember) {
  clearSession();
  (remember ? localStorage : sessionStorage).setItem(KEY, JSON.stringify({ accessToken, refreshToken }));
}

export function clearSession() {
  localStorage.removeItem(KEY);
  sessionStorage.removeItem(KEY);
}

// An error that carries the API's friendly messages
export class ApiError extends Error {
  constructor(messages, status, data) {
    super(messages.join(" "));
    this.messages = messages;
    this.status = status;
    this.data = data;
  }
}

// Swap the refresh token for a new access token (returns true if it worked)
async function refreshSession() {
  const session = readSession();
  if (!session?.refreshToken) return false;

  const res = await fetch(`${API_URL}/api/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: session.refreshToken }),
  });
  if (!res.ok) {
    if (readSession()?.refreshToken !== session.refreshToken) return false;
    clearSession();
    return false;
  }
  const remember = localStorage.getItem(KEY) !== null;
  if (readSession()?.refreshToken !== session.refreshToken) return false;
  saveSession(tokens(await res.json()), remember);
  return true;
}

// api("/api/wallets") or api("/api/wallets", { method: "POST", body: {...} })
async function request(path, { method = "GET", body, media } = {}) {
  const send = () => {
    const session = readSession();
    return fetch(`${API_URL}${path}`, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(session ? { Authorization: `Bearer ${session.accessToken}` } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
    });
  };

  let res;
  try {
    res = await send();
  } catch {
    throw new ApiError(["Can't reach PaySplit right now. Check your connection and try again."], 0);
  }

  // Token expired? Get a fresh one quietly and try ONCE more.
  if (res.status === 401 && (path === "/api/auth/me" || !path.startsWith("/api/auth/")) && hasSession() && (await refreshOnce())) {
    res = await send();
  }

  if (media && res.ok) {
    if (res.headers.get("content-type")?.split(";")[0] !== media)
      throw new ApiError(["Unexpected file format. Please try again."], 502);
    return res.blob();
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (path === "/api/auth/register") {
    if (res.status === 202 && typeof data?.message === "string") return data;
    const fallback = res.status === 429 ? "Too many attempts. Wait before retrying." :
      res.status >= 500 ? "Registration service unavailable. Check the backend and email delivery logs." :
      "Registration could not be confirmed. Check the API connection.";
    const reason = typeof data?.detail === "string" ? data.detail : fallback;
    throw new ApiError([reason + " (HTTP " + res.status + ")"], res.status);
  }
  if (!data) throw new ApiError(["Invalid API response (HTTP " + res.status + ")"],res.status);
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map(x => x.msg) : [data.detail || "This request is unavailable."];
    throw new ApiError(detail, res.status, data);
  }
  return data;
}

export function personal(path, body) {
  return request("/api/wallets/personal/" + path, body ? { method: "POST", body } : {});
}

// Money: kobo (whole numbers) -> "₦850,000.00"
export function naira(kobo) {
  return "₦" + (kobo / 100).toLocaleString("en-NG", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

let refreshing;
function refreshOnce() {
  refreshing ??= refreshSession().finally(() => { refreshing = undefined; });
  return refreshing;
}

function tokens(data) {
  if (!data.access_token || !data.refresh_token) throw new ApiError(["Invalid sign-in response."], 502);
  return { accessToken: data.access_token, refreshToken: data.refresh_token };
}

function period(offset = 0) {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Africa/Lagos", year: "numeric", month: "2-digit",
  }).formatToParts(new Date());
  const get = type => Number(parts.find(x => x.type === type).value);
  return new Date(Date.UTC(get("year"), get("month") - 1 - offset, 1)).toISOString().slice(0, 7);
}

const summary = month => request("/api/notifications/monthly-summary?month=" + month);

export async function api(path, options = {}) {
  const { method = "GET", body } = options;
  if (method === "POST" && /^\/api\/admin\/users\/[a-f0-9-]{36}\/salary-(review|checkout)$/.test(path))
    return request(path,{method,body});
  if (path.startsWith("/api/admin/") && method === "GET") return staffView(path,request,ApiError);
  if (path.startsWith("/api/kyc/") || path === "/api/notifications/preferences" ||
      (path === "/api/salary-account" && method === "POST"))
    return onboarding(path,options,request,ApiError);
  if (/^\/api\/(wallets|beneficiaries|splits|rules)(?:[/?]|$)/.test(path)) {
    const mapped = await moneyApi(path, options, request, ApiError);
    if (mapped !== undefined) return mapped;
  }
  if (path.startsWith("/api/dashboard?v=")) path = "/api/dashboard";
  if (path.startsWith("/api/transactions?walletId=")) {
    const params = new URLSearchParams(path.split("?")[1]);
    return api("/api/recent?limit=50&wallet_id=" + encodeURIComponent(params.get("walletId")));
  }
  if (method === "GET" && path.startsWith("/api/transactions?")) return ledgerPage(path, request);
  if (method === "GET" && /^\/api\/transactions\/[a-f0-9-]{36}$/i.test(path)) return entry(await request(path));
  if (method === "POST") {
    if (/^\/api\/notifications\/[a-f0-9-]+\/read$/i.test(path)) return request(path, { method: "PUT" });
    if (path === "/api/auth/forgot-password" || path === "/api/auth/reset-password") {
      const email = body.email.trim();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw new ApiError(["Enter a valid email."],400);
      const payload = {email};
      const reset = path.endsWith("/reset-password");
      if (reset) {
        const {code,password,confirmPassword} = body;
        if (!/^[0-9]{6,10}$/.test(code)) throw new ApiError(["Enter your recovery code."],400);
        if (password !== confirmPassword || password.length < 8 || password.length > 256)
          throw new ApiError(["Use matching passwords of 8 to 256 characters."],400);
        Object.assign(payload,{code,password,confirmPassword});
      }
      const result = await request(path,{method,body:payload});
      if (!result?.message) throw new ApiError(["Recovery service unavailable."],502);
      return result;
    }
    if (path === "/api/auth/logout") return request(path, options);
    if (path === "/api/auth/signup" || path === "/api/auth/login") {
      const signup = path.endsWith("/signup");
      const data = await request(signup ? "/api/auth/register" : path, {
        method, body: { email: body.email.trim(), password: body.password },
      });
      return signup ? data : tokens(data);
    }
  }
  if (method === "PUT" && path === "/api/me/income") {
    const day = body.expectedSalaryDay;
    if (day !== null && (!Number.isInteger(day) || day < 1 || day > 31))
      throw new ApiError(["Enter a day from 1 to 31 or leave it blank."], 422);
    return request("/api/settings/payday", { method, body: { day } });
  }
  if (method === "PUT" && path === "/api/me/details") {
    const phone = body.phone.replace(/[ ()-]/g, "").replace(/^0/, "+234");
    return request("/api/onboarding/profile", { method, body: {
      first_name: body.firstName.trim(), last_name: body.lastName.trim(),
      phone_number: phone, country: "NG",
    } });
  }
  if (method === "GET") {
    if (path === "/api/payday") {
      const d = await request("/api/dashboard");
      return { expectedSalaryDay: d.expected_salary_day, nextExpectedSalaryDate: d.next_expected_salary_date };
    }
    if (path === "/api/salary-account") {
      const a = await request(path);
      return { status: a.status, accountNumber: a.account_number, accountName: a.account_name,
        bankName: a.bank_name, sandbox: a.sandbox };
    }
    if (path === "/api/me") {
      const me = await request("/api/auth/me");
      const state = await request("/api/onboarding/status");
      return { ...me, accountId: me.id, accountStatus: state.salary_account_status,
        kycComplete: state.kyc_complete, profileComplete: state.profile_complete, role: me.role === "admin" ? "admin" : "user",
        firstName: me.first_name || me.email.split("@")[0], lastName: me.last_name || "",
        phone: me.phone, memberSince: me.member_since, kycStatus: state.kyc_status };
    }
    if (path === "/api/dashboard") {
      const d = await request(path);
      const m = d.month_to_date;
      const report = await summary(m.as_of.slice(0, 7));
      return {
        salaryBalanceKobo: d.salary_balance_kobo, walletsTotalKobo: d.total_wallet_balance_kobo,
        walletsCount: d.wallets.length, activeRules: d.active_rule_count,
        nextSplitRunDate: d.next_expected_split_date, expectedSalaryDay: d.expected_salary_day,
        nextExpectedSalaryDate: d.next_expected_salary_date, salaryStatusThisMonth: m.salary_received_kobo > 0 ? "received":"awaited", changeFromLastMonthPercent: null,
        salaryReceivedThisMonthKobo: m.salary_received_kobo, pendingThisMonthKobo: m.pending_allocations_kobo,
        allocatedThisMonthKobo: m.completed_allocations_kobo,
        toWalletsThisMonthKobo: report.wallet_credits_kobo,
        toBeneficiariesThisMonthKobo: report.beneficiary_paid_kobo,
        salaryAccount: d.salary_account && { status: d.setup.salary_account_status, accountNumber: d.salary_account.account_number },
        fundStatus: d.salary_balance_kobo > 0 && d.active_rule_count > 0 ? "ready" : "unavailable",
      };
    }
    if (path.startsWith("/api/dashboard/cashflow?")) {
      const months = Number(path.split("=")[1]);
      if (![3, 6, 12].includes(months)) throw new ApiError(["Invalid period"], 400);
      const rows = [];
      for (let i = 0; i < months; i += 3) {
        const batch = await Promise.all([0, 1, 2].map(n => summary(period(i + n))));
        for (const r of batch) rows.unshift({ month: r.month, walletsKobo: r.wallet_credits_kobo, beneficiariesKobo: r.beneficiary_paid_kobo });
      }
      return rows;
    }
    if (path === "/api/notifications") {
      const data = await request(path);
      return { unreadCount: data.unread_count, items: data.items.map(n => ({
        ...n, type: n.kind, title: n.kind.replaceAll("_", " "), body: n.message, createdAt: n.created_at, read: Boolean(n.read_at),
      })) };
    }
    if (path.startsWith("/api/recent?")) {
      const params = new URLSearchParams(path.split("?")[1]);
      const type = params.get("type");
      params.delete("type");
      if (type) params.set("kind", type === "wallet_allocation" ? "wallet" : "beneficiary");
      const rows = await request("/api/transactions?" + params);
      return { items: rows.map(t => ({
        ...t, type: ({ salary: "salary_in", wallet: "wallet_allocation", beneficiary: "beneficiary_transfer" })[t.kind] || t.kind,
        createdAt: t.recorded_at, amountKobo: t.amount_kobo, from: t.source_label ?? t.source, to: t.destination_label ?? t.destination,
      })) };
    }
  }
  throw new ApiError(["This feature is not connected yet."], 501);
}

export function statement(start,end,format) {
  const date = /^\d{4}-\d{2}-\d{2}$/;
  if (!date.test(start) || !date.test(end) || start > end || !["pdf","csv"].includes(format))
    throw new ApiError(["Choose a valid start and end date."],400);
  const pdf = format === "pdf";
  return request("/api/transactions/statement" + (pdf ? ".pdf" : "") + "?" +
    new URLSearchParams({start,end}), { media: pdf ? "application/pdf" : "text/csv" });
}

export function receipt(transaction) {
  if (!transaction.receiptAvailable || !/^[a-f0-9-]{36}$/i.test(transaction.id))
    throw new ApiError(["This transaction has no receipt."],409);
  return request("/api/transactions/" + transaction.id + "/receipt", {media:"application/pdf"});
}
