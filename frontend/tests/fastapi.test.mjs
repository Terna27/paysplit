import { test } from "node:test";
import assert from "node:assert/strict";
import { api, saveSession, clearSession } from "../src/api.js";

function store() {
  const m = new Map();
  return { getItem: k => m.get(k) ?? null, setItem: (k,v) => m.set(k,v), removeItem: k => m.delete(k) };
}
globalThis.localStorage = store();
globalThis.sessionStorage = store();
const credentials = { email: "demo@example.org", password: "example123" };
const calls = [];
const replies = [];
globalThis.fetch = async (path, init) => {
  calls.push({ path, ...init });
  const [data,status=200] = replies.shift();
  return Response.json(data,{status});
};
test("registration sends only FastAPI credentials", async () => {
  replies.push([{},202]);
  await api("/api/auth/signup",{method:"POST",body:{...credentials,confirmPassword:"ignored"}});
  assert.equal(calls.at(-1).path,"/api/auth/register");
  assert.deepEqual(JSON.parse(calls.at(-1).body), credentials);
});
test("sign in, load profile, refresh once and retry",async () => {
  replies.push([{access_token:"a",refresh_token:"b"}],[{},401],[{access_token:"c",refresh_token:"d"}],[{email:credentials.email}],[{kyc_status:"approved"}]);
  saveSession(await api("/api/auth/login",{method:"POST",body:credentials}),false);
  assert.equal((await api("/api/me")).kycStatus,"approved");
  assert.deepEqual(JSON.parse(calls.at(-3).body),{refresh_token:"b"});
  assert.equal(calls.at(-2).headers.Authorization,"Bearer c");
  clearSession();
});
test("dashboard preserves kobo and monthly totals",async () => {
  replies.push([{salary_balance_kobo:1245,wallets:[],month_to_date:{as_of:"2026-12-01"}}],[{wallet_credits_kobo:350}]);
  const dashboard=await api("/api/dashboard");
  assert.equal(dashboard.salaryBalanceKobo,1245);
  assert.equal(dashboard.toWalletsThisMonthKobo,350);
});
test("unsupported payment cannot reach the network",async () => {
  const count=calls.length;
  await assert.rejects(api("/api/transfers",{method:"POST"}),{status:501});
  assert.equal(calls.length,count);
});
