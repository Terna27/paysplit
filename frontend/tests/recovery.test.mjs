import test from "node:test";
import assert from "node:assert/strict";
import {api} from "../src/api.js";
globalThis.localStorage=globalThis.sessionStorage={getItem:()=>null};
const calls=[];
globalThis.fetch=async(path,init)=>{
  calls.push([path, JSON.parse(init.body)]);
  return Response.json({message:"ok"});
};
const email="demo@example.org";
const reset="/api/auth/reset-password";
test("recovery request only sends trimmed email",async()=>{
  await api("/api/auth/forgot-password",{method:"POST",body:{email:" "+email,password:"unused"}});
  assert.deepEqual(calls.at(-1)[1],{email});
});
test("mismatched passwords never consume the code",async()=>{
  const count=calls.length;
  await assert.rejects(api(reset,{method:"POST",body:{email,code:"012345",password:"example123",confirmPassword:"different"}}));
  assert.equal(calls.length,count);
});
test("preserve leading zeroes in recovery codes",async()=>{
  for(const code of ["012345","01234567","0123456789"]){
    await api(reset,{method:"POST",body:{email,code,password:"example123",confirmPassword:"example123"}});
    assert.equal(calls.at(-1)[1].code,code);
  }
});
