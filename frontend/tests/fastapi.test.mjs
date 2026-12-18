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
  const reply = replies.shift();
  if (reply instanceof Response) return reply;
  const [data,status=200] = reply;
  return Response.json(data,{status});
};
test("registration sends only FastAPI credentials", async () => {
  replies.push([{message:"Check your email"},202]);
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

const wid="00000000-0000-4000-8000-000000000001";
const rid="00000000-0000-4000-8000-000000000002";
const row={id:rid,wallet_id:wid,name:"Rent",priority:2,basis_points:2500,destination:"Rent",active:false};
const lastBody=()=>JSON.parse(calls.at(-1).body);
test("wallet saves whole kobo and links a rule",async()=>{
  replies.push([{id:wid,split_rule_id:rid,balance_kobo:200,allocated_kobo:300,returned_to_salary_kobo:100}]);
  const w=await api("/api/wallets",{method:"POST",body:{name:"Rent",category:"Rent",targetKobo:4050,accentColor:"red"}});
  assert.deepEqual(lastBody(),{name:"Rent",category:"Rent",target_amount_kobo:4050});
  assert.equal(w.totalMovedBackKobo,100);
  assert.equal(w.ruleId,rid);
});
test("unverified beneficiaries stay masked and preserve leading zeros on submission",async()=>{
  replies.push([{account_number:"******6789",payment_eligible:false}]);
  const b=await api("/api/beneficiaries",{method:"POST",body:{name:"Example",bankCode:"035",accountNumber:"0123456789",accountName:"Untrusted",category:"Family"}});
  assert.equal(lastBody().account_number,"0123456789");
  assert.equal(lastBody().account_name,undefined);
  assert.equal(b.paymentEligible,false);
  assert.equal(b.accountNumberMasked,"******6789");
});
test("rule activation sends exactly the reviewed values",async()=>{
  replies.push([[row]],[{...row,active:true}]);
  const [r]=await api("/api/rules?status=paused&v=1");
  assert.equal(r.value,2500);
  await api("/api/rules/"+rid+"/activate",{method:"POST",body:r});
  assert.equal(calls.at(-1).path,"/api/split-rules/"+rid+"/activate");
  assert.deepEqual(lastBody(),{wallet_id:wid,name:"Rent",priority:2,basis_points:2500});
  await assert.rejects(api("/api/rules/"+rid+"/activate",{method:"POST"}),{status:400});
});
test("fixed rule edit preserves beneficiary destination",async()=>{
  replies.push([{...row,wallet_id:null,beneficiary_id:wid,fixed_kobo:2200,basis_points:null}]);
  const r=await api("/api/rules/"+rid,{method:"PUT",body:{destinationType:"beneficiary",destinationId:wid,method:"fixed",value:2200,name:"Family",priority:1}});
  assert.equal(lastBody().fixed_kobo,2200);
  assert.equal(lastBody().beneficiary_id,wid);
  assert.equal(r.status,"paused");
});
test("split simulation only calls preview and rules",async()=>{
  replies.push([{remaining_kobo:750,allocations:[{destination:"wallet:"+wid,status:"planned",planned_kobo:250}]}],[[row]]);
  const plan=await api("/api/rules/preview?salaryKobo=1000");
  assert.equal(plan.allocations[0].actual,250);
  assert.equal(plan.allocations[0].ruleId,rid);
  assert.equal(calls.at(-2).path,"/api/split-rules/preview");
});
test("wallet movement requires the previewed amount and keeps request ID",async()=>{
  const path="/api/wallets/"+wid;
  replies.push([{wallet_id:wid,salary_account_id:rid,amount_kobo:400}],[{amount_kobo:400,transaction_id:rid}]);
  const preview=await api(path+"/review",{method:"POST",body:{amountKobo:400}});
  const move=amountKobo=>api(path+"/move",{method:"POST",body:{preview,amountKobo,confirmed:true,requestId:wid}});
  await assert.rejects(move(401),{status:400});
  await move(400);
  assert.deepEqual(lastBody(),{amount_kobo:400,salary_account_id:rid,request_id:wid,confirmed:true});
});
test("Run Now requires explicit confirmation and the payment review hash",async()=>{
  const hash="a".repeat(64);
  replies.push([[{payment_id:rid}]],[{payment_id:rid,review_hash:hash,allocations:[],can_execute:true}],[{id:wid,allocations:[],remaining_kobo:20}]);
  const path="/api/splits/run-now";
  const {preview}=await api(path);
  await assert.rejects(api(path,{method:"POST",body:{preview}}),{status:400});
  await api(path,{method:"POST",body:{preview,confirmed:true}});
  assert.equal(calls.at(-1).path,path+"/"+rid+"/confirm");
  assert.deepEqual(lastBody(),{review_hash:hash,confirmed:true});
});
test("empty split history stays empty",async()=>{
  replies.push([[]]);
  assert.deepEqual(await api("/api/splits?limit=10"),{items:[]});
});

import { statement, receipt } from "../src/api.js";
const payment = {id:rid,reference:rid,kind:"salary",amount_kobo:2050,status:"confirmed",receipt_available:true};
test("ledger uses Lagos date filters, wallet, kind and one extra row",async()=>{
  replies.push([Array(21).fill(payment)]);
  const result=await api("/api/transactions?page=2&type=salary_in&from=2026-12-01&to=2026-12-14&walletId="+wid);
  const params=new URLSearchParams(calls.at(-1).path.split("?")[1]);
  assert.equal(params.get("offset"),"20");
  assert.equal(params.get("limit"),"21");
  assert.equal(params.get("wallet_id"),wid);
  assert.equal(params.get("start"),"2026-12-01");
  assert.equal(params.get("end"),"2026-12-14");
  assert.equal(params.get("kind"),"salary");
  assert.equal(result.items.length,20);
  assert.equal(result.hasNext,true);
  assert.equal(result.items[0].amountKobo,2050);
});
test("empty beneficiary filter has no next page",async()=>{
  replies.push([[]]);
  const result=await api("/api/transactions?page=1&type=beneficiary_transfer&beneficiaryId="+wid);
  assert.equal(result.hasNext,false);
  assert.match(calls.at(-1).path,/beneficiary_id=/);
  assert.match(calls.at(-1).path,/kind=beneficiary/);
});
test("pending transaction does not request a receipt",async()=>{
  replies.push([{...payment,status:"pending"}]);
  const t=await api("/api/transactions/"+rid);
  const count=calls.length;
  assert.throws(()=>receipt(t),{status:409});
  assert.equal(calls.length,count);
});
test("confirmed transaction downloads authenticated PDF",async()=>{
  saveSession({accessToken:"demo",refreshToken:"demo"},false);
  replies.push([payment],new Response("%PDF-test",{headers:{"Content-Type":"application/pdf"}}));
  const file=await receipt(await api("/api/transactions/"+rid));
  assert.equal(await file.text(),"%PDF-test");
  assert.equal(calls.at(-1).path,"/api/transactions/"+rid+"/receipt");
  assert.equal(calls.at(-1).headers.Authorization,"Bearer demo");
  clearSession();
});
test("CSV and PDF statement dates are sent to separate routes",async()=>{
  for (const [format,media] of [["csv","text/csv; charset=utf-8"],["pdf","application/pdf"]]){
    replies.push(new Response("test",{headers:{"Content-Type":media}}));
    const file=await statement("2026-12-01","2026-12-14",format);
    assert.equal(await file.text(),"test");
    assert.equal(calls.at(-1).path,"/api/transactions/statement"+(format==="pdf"?".pdf":"")+"?start=2026-12-01&end=2026-12-14");
  }
});
test("invalid dates and unexpected download formats fail clearly",async()=>{
  assert.throws(()=>statement("2026-12-14","2026-12-01","pdf"),{status:400});
  replies.push(new Response("<html/>",{headers:{"Content-Type":"text/html"}}));
  await assert.rejects(statement("2026-12-01","2026-12-14","pdf"),{status:502});
});

test("unread salary alerts expose the type used by the dashboard", async () => {
  const kinds = ["salary_received", "split_completed", "role.changed"];
  replies.push([{ unread_count: 3, items: kinds.map(kind => ({ kind, read_at: null })) }]);
  const { items } = await api("/api/notifications");
  assert.deepEqual(items.map(n => n.type), kinds);
  assert.deepEqual(items.map(n => !n.read && n.type.startsWith("role.")), [false, false, true]);
});

test("Kora sandbox bank labels and verified beneficiary keep ten zeroes",async()=>{
  replies.push([[{bank_code:"033",bank_name:"UBA",sandbox_test:true}]]);
  const banks=await api("/api/beneficiaries/banks");
  assert.equal(banks[0].sandboxTest,true);
  replies.push([{account_name:"Test Recipient"}]);
  const lookup=await api("/api/beneficiaries/resolve",{method:"POST",body:{bankCode:"033",accountNumber:"0000000000"}});
  assert.equal(lookup.account_name,"Test Recipient");
  assert.equal(calls.at(-1).path,"/api/beneficiaries/resolve");
  assert.deepEqual(JSON.parse(calls.at(-1).body),{bank_code:"033",account_number:"0000000000"});
  replies.push([{id:"demo",bank_code:"033",account_number:"******0000",payment_eligible:true}]);
  const b=await api("/api/beneficiaries",{method:"POST",body:{name:"Test",category:"Family",bankCode:"033",accountNumber:"0000000000"}});
  assert.equal(JSON.parse(calls.at(-1).body).account_number,"0000000000");
  assert.equal(b.paymentEligible,true);
  assert.equal(b.accountNumberMasked,"******0000");
});

test("outgoing transfers request beneficiary entries and preserve pending status", async () => {
  replies.push([[{...payment, kind:"beneficiary", destination:"beneficiary:"+wid, status:"pending"}]]);
  const result = await api("/api/transactions?type=beneficiary_transfer&page=1");
  assert.equal(calls.at(-1).path, "/api/transactions?offset=0&limit=21&kind=beneficiary");
  assert.equal(result.items[0].to, "beneficiary:"+wid);
  assert.equal(result.items[0].status, "pending");
  assert.equal(result.items[0].receiptAvailable, false);
});

test("recipient totals stay in kobo and labels preserve destination identifiers", async () => {
  replies.push([[{id:wid,total_sent_kobo:5000000}]]);
  assert.equal((await api("/api/beneficiaries"))[0].totalSentKobo,5000000);
  replies.push([[{...payment,kind:"beneficiary",destination:"beneficiary:"+wid,destination_label:"Dad"}]]);
  const [row] = (await api("/api/transactions?page=1")).items;
  assert.equal(row.to,"Dad");
  assert.equal(row.destination,"beneficiary:"+wid);
});
