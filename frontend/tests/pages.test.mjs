import test from "node:test";
import assert from "node:assert/strict";
import {onRequest} from "../functions/api/[[path]].js";
import {api} from "../src/api.js";
globalThis.localStorage=globalThis.sessionStorage={getItem:()=>null};
const call=(path,options)=>onRequest({request:new Request("https://example.org/api/"+path,options)});
test("proxy retains auth and date filters, strips cookies and disables caching",async()=>{
  globalThis.fetch=async (url,init)=>{
    assert.equal(url,"https://paysplit-backend-a8ap.onrender.com/transactions/statement.pdf?start=2026-12-01");
    assert.equal(init.headers.get("Authorization"),"Bearer test");
    assert.equal(init.headers.has("Cookie"),false);
    return new Response("%PDF-file",{headers:{"Content-Type":"application/pdf","Set-Cookie":"secret=x"}});
  };
  const r=await call("transactions/statement.pdf?start=2026-12-01",{headers:{Authorization:"Bearer test",Cookie:"demo=y"}});
  assert.equal(await r.text(),"%PDF-file");
  assert.equal(r.headers.has("Set-Cookie"),false);
  assert.match(r.headers.get("Cache-Control"),/no-store/);
});
test("registration is posted to the FastAPI signup route",async()=>{
  globalThis.fetch=async (url,init)=>{
    assert.equal(url,"https://paysplit-backend-a8ap.onrender.com/auth/register");
    assert.equal(await new Response(init.body).text(),"{}");
    return Response.json({message:"Check email"},{status:202});
  };
  assert.equal((await call("auth/register",{method:"POST",body:"{}"})).status,202);
});
test("proxy blocks unrelated paths and redirects",async()=>{
  globalThis.fetch=async ()=>Response.redirect("https://example.org/");
  assert.equal((await call("webhooks/hepaid")).status,404);
  assert.equal((await call("dashboard")).status,502);
});
test("HTML and gateway errors never count as successful registration",async()=>{
  for (const status of [200,502,503]){
    globalThis.fetch=async ()=>new Response("<html></html>",{status});
    await assert.rejects(api("/api/auth/signup",{method:"POST",body:{email:"test@example.org",password:"example123"}}),new RegExp("HTTP "+status));
  }
});
