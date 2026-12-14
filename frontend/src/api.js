// Every request to the PaySplit API goes through here.
const API_URL = import.meta.env.VITE_API_URL;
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
    body: JSON.stringify({ refreshToken: session.refreshToken }),
  });
  if (!res.ok) {
    clearSession();
    return false;
  }
  const remember = localStorage.getItem(KEY) !== null;
  saveSession(await res.json(), remember);
  return true;
}

// api("/api/wallets") or api("/api/wallets", { method: "POST", body: {...} })
export async function api(path, { method = "GET", body } = {}) {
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
  if (res.status === 401 && hasSession() && (await refreshSession())) {
    res = await send();
  }

  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(data.errors || ["Something went wrong. Please try again."], res.status, data);
  return data;
}

// Money: kobo (whole numbers) -> "₦850,000.00"
export function naira(kobo) {
  return "₦" + (kobo / 100).toLocaleString("en-NG", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
