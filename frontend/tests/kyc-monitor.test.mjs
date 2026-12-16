import test from "node:test";
import assert from "node:assert/strict";
import { monitorKyc } from "../src/kycMonitor.js";

function fixture(api) {
  let next, time=0, visible=true;
  const results=[], delays=[];
  const stop=monitorKyc({api, onResult:s=>results.push(s),onDelay:s=>delays.push(s),
    visible:()=>visible, now:()=>time, schedule:fn=>{next=fn;}, cancel:()=>{next=null;}});
  return {results,delays,stop, async tick(t,show=true) {
    time=t;visible=show;
    const cb=next;next=null;
    if(cb) await cb();
  }};
}
test("webhook approval closes the monitor once",async()=>{
  const f=fixture(async()=>({kyc_status:"approved",kyc_complete:true}));
  await f.tick(4000); await f.tick(10000);
  assert.deepEqual(f.results,[{kyc_status:"approved",kyc_complete:true}]);
});
test("slow webhook triggers server reconciliation and review stays unapproved",async()=>{
  const calls=[];
  const f=fixture(async(path,opts)=>{
    calls.push([path,opts?.method]);
    return path.endsWith("refresh") ? {status:"in_review"} :
      {kyc_status:calls.length>2?"in_review":"pending",kyc_complete:false};
  });
  await f.tick(22000,false);
  assert.equal(calls.length,0);
  await f.tick(25000);
  assert.equal(calls.length,3);
  assert.deepEqual(calls[1],["/api/kyc/refresh","POST"]);
  assert.equal(f.results[0].kyc_complete,false);
});
test("network failure and timeout never approve",async()=>{
  const f=fixture(async()=>{throw Error("offline");});
  for(const t of [5000,17000,29000,601000]) await f.tick(t);
  assert.deepEqual(f.delays,[false,true]);
  assert.deepEqual(f.results,[]);
});
test("discard late result on unmount",async()=>{
  let finish;
  const f=fixture(()=>new Promise(resolve=>{finish=resolve;}));
  const run=f.tick(5000);
  f.stop();finish({kyc_status:"approved"});await run;
  assert.deepEqual(f.results,[]);
});

test("QR screen closes on return from phone once the server reports review", async()=>{
  let wake, time=0, state="pending", polls=0;
  const results=[];
  const stop=monitorKyc({active:true, visible:()=>true, now:()=>time,
    subscribe(fn){wake=fn;return ()=>{wake=null;};},
    api:async path=>{
      polls++;
      if(path.endsWith("refresh"))return {status:state="in_review"};
      return {kyc_status:state,kyc_complete:false};
    },onResult:s=>results.push(s),onDelay:()=>assert.fail()});
  try {
    await wake();
    assert.deepEqual(results,[]);
    time=8500;
    await Promise.all([wake(),wake()]);
    await wake();
    assert.equal(polls,4);
    assert.deepEqual(results,[{kyc_status:"in_review",kyc_complete:false}]);
  } finally {stop();}
  assert.equal(wake,null);
});
