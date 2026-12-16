import test from "node:test";
import assert from "node:assert/strict";
import {api} from "../src/api.js";
const store = {getItem:()=>null};
globalThis.localStorage = globalThis.sessionStorage = store;
const calls=[];
let reply;
globalThis.fetch = async (url,options)=>{
  calls.push({url,...options});
  return Response.json(reply);
};
test("status uses the authenticated KYC endpoint",async()=>{
  reply={kyc_status:"approved",kyc_complete:false};
  assert.equal((await api("/api/kyc/status")).kyc_complete,false);
  assert.equal(calls.at(-1).url,"/api/kyc/status");
});
test("start only sends an empty POST and returns the Dojah link",async()=>{
  reply={verification_url:"https://identity.dojah.io/verify/abc-123"};
  const result=await api("/api/kyc/start",{method:"POST",body:{unused:"ignore"}});
  assert.equal(result.url,reply.verification_url);
  assert.equal(calls.at(-1).body,undefined);
});
test("untrusted verification links are rejected",async()=>{
  reply={verification_url:"https://identity.dojah.io.example.org/verify/test"};
  await assert.rejects(api("/api/kyc/start",{method:"POST"}),{status:502});
});
test("refresh only requests current status",async()=>{
  reply={status:"in_review"};
  assert.equal((await api("/api/kyc/refresh",{method:"POST"})).status,"in_review");
  assert.equal(calls.at(-1).method,"POST");
});
test("sandbox account requires confirmation",async()=>{
  const count=calls.length;
  await assert.rejects(api("/api/salary-account",{method:"POST"}),{status:400});
  assert.equal(calls.length,count);
  reply={status:"pending"};
  await api("/api/salary-account",{method:"POST",body:{confirmed:true}});
  assert.equal(calls.at(-1).body,undefined);
});
test("reminder lead times and disabling map to the API",async()=>{
  for (const value of [1,7,null]){
    reply={payday_days_before:value};
    await api("/api/notifications/preferences",{method:"PUT",body:reply});
    assert.deepEqual(JSON.parse(calls.at(-1).body),reply);
  }
});
test("invalid reminder options are blocked",async()=>{
  for (const value of [0,8,"3",1.5]) await assert.rejects(api("/api/notifications/preferences",
    {method:"PUT",body:{payday_days_before:value}}),{status:400});
});

test("fresh verification validates the hosted URL and handles delayed completion",async()=>{
  reply={status:"updated"};
  assert.deepEqual(await api("/api/kyc/fresh",{method:"POST"}),{updated:true});
  reply={verification_url:"https://identity.dojah.io/verify/new-session"};
  assert.equal((await api("/api/kyc/fresh",{method:"POST"})).url,reply.verification_url);
  reply={verification_url:"https://example.com/verify/test"};
  await assert.rejects(api("/api/kyc/fresh",{method:"POST"}),{status:502});
});
