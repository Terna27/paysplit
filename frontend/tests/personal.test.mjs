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
