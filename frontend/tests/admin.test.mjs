import test from "node:test";
import assert from "node:assert/strict";
import {api} from "../src/api.js";

globalThis.localStorage=globalThis.sessionStorage={getItem:()=>null};
let replies=[];
const calls=[];
globalThis.fetch=async (path,options)=>{
  calls.push({path,options});
  const [body,status=200]=replies.shift();
  return Response.json(body,{status});
};
test("account without server role defaults to user",async()=>{
  replies=[[{email:"sample@example.org",first_name:"Ada"}],[{}]];
  const user=await api("/api/me");
  assert.equal(user.role,"user");
  assert.equal(user.firstName,"Ada");
});
test("overview stops on access denial",async()=>{
  replies=[[{detail:"Administrator access required"},403]];
  const n=calls.length;
  await assert.rejects(api("/api/admin/overview"),{status:403});
  assert.equal(calls.length,n+1);
});
test("overview displays masked account and whole kobo",async()=>{
  replies=[[{users:1,verified:1,unverified:0,payments:1,confirmed_salary_kobo:1555}],
    [[{name:"Ada",account:"******3210",setup:{kyc_status:"approved"}}]],[[{amount_kobo:1555}]]];
  const d=await api("/api/admin/overview");
  assert.equal(d.recentUsers[0].accountNumber,"******3210");
  assert.equal(d.recentSalaries[0].amountKobo,1555);
});
test("unsupported staff changes never leave React",async()=>{
  const n=calls.length;
  await assert.rejects(api("/api/admin/users",{method:"POST",body:{role:"admin"}}));
  assert.equal(n,calls.length);
});

test("salary review sends whole kobo without requesting payment", async()=>{
  const n=calls.length;
  const path="/api/admin/users/00000000-0000-4000-8000-000000000001/salary-review";
  replies=[[{remaining:30000000}]];
  const d=await api(path,{method:"POST",body:{amount_kobo:50000000}});
  assert.equal(d.remaining,30000000);
  assert.equal(calls.length,n+1);
  assert.deepEqual(JSON.parse(calls[n].options.body),{amount_kobo:50000000});
  assert.equal(calls[n].path,path);
});
