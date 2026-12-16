import test from "node:test";
import assert from "node:assert/strict";
import { personal } from "../src/api.js";

test("PayTag review uses the authenticated wallet proxy without a PIN", async t => {
  const local = {getItem:()=> JSON.stringify({accessToken:"test-only"})};
  globalThis.localStorage = local;
  t.after(()=>{ delete globalThis.localStorage; });
  const body = {tag:"@john",amount_kobo:125};
  t.mock.method(globalThis,"fetch",async (path, options)=>{
    assert.equal(path,"/api/wallets/personal/preview");
    assert.equal(options.headers.Authorization,"Bearer test-only");
    assert.equal(options.method,"POST");
    assert.deepEqual(JSON.parse(options.body),body);
    return Response.json({name:"John T."});
  });
  assert.equal((await personal("preview",body)).name,"John T.");
});

test("salary funding uses its own preview, confirmation and status routes", async t => {
  globalThis.localStorage = {getItem:()=> JSON.stringify({accessToken:"test-only"})};
  t.after(()=>{ delete globalThis.localStorage; });
  const paths = [];
  t.mock.method(globalThis, "fetch", async (path, opts)=>{
    paths.push([path,opts.method]);
    assert.equal(opts.headers.Authorization, "Bearer test-only");
    return Response.json({});
  });
  await personal("fund/preview", {tag:"@test", amount_kobo:123});
  await personal("fund", {confirmed:true});
  await personal("fund/status/test");
  assert.deepEqual(paths, [
    ["/api/wallets/personal/fund/preview","POST"],
    ["/api/wallets/personal/fund","POST"],
    ["/api/wallets/personal/fund/status/test","GET"]
  ]);
});
