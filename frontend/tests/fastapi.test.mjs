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

test("profile uses authenticated ID and fetches active salary details separately", async () => {
  replies.push([{id:"owner",email:credentials.email}], [{kyc_complete:true,salary_account_status:"active"}],
    [{status:"active",account_number:"0000001234",bank_name:"Demo",sandbox:true}]);
  const user = await api("/api/me");
  assert.equal(user.accountId, "owner");
  assert.equal(user.kycComplete, true);
  assert.equal(user.memberSince, undefined);
  const account = await api("/api/salary-account");
  assert.equal(calls.at(-1).path, "/api/salary-account");
  assert.equal(account.accountNumber, "0000001234");
  assert.equal(account.bankName, "Demo");
  assert.equal(account.sandbox, true);
});
test("account error stays separate from an empty account", async () => {
  replies.push([{detail:"Temporarily unavailable"},503]);
  await assert.rejects(api("/api/salary-account"), {status:503});
});
test("payday reads the configured day and writes only an allowed day", async () => {
  replies.push([{expected_salary_day:25}], [{expected_salary_day:28}]);
  assert.equal((await api("/api/payday")).expectedSalaryDay,25);
  const save = expectedSalaryDay => api("/api/me/income",{method:"PUT",body:{expectedSalaryDay}});
  await assert.rejects(save(32), {status:422});
  await save(28);
  assert.equal(calls.at(-1).path,"/api/settings/payday");
  assert.deepEqual(JSON.parse(calls.at(-1).body),{day:28});
});
test("onboarding normalizes Nigerian numbers and omits other fields",async () => {
  replies.push([{profile_complete:true}]);
  await api("/api/me/details",{method:"PUT",body:{firstName:"Test",lastName:"User",phone:"08012345678"}});
  assert.deepEqual(JSON.parse(calls.at(-1).body),{country:"NG",first_name:"Test",last_name:"User",phone_number:"+2348012345678"});
});
