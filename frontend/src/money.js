// Convert FastAPI payloads to the existing React view models. All currency stays in kobo.
function wallet(w) {
  return { ...w, balanceKobo:w.balance_kobo, targetKobo:w.target_amount_kobo,
    progressPercent:w.progress_percent, ruleId:w.split_rule_id,
    totalAllocatedKobo:w.allocated_kobo, totalMovedBackKobo:w.returned_to_salary_kobo };
}
function rule(r) {
  return { id:r.id, name:r.name, priority:r.priority, destinationName:r.destination,
    destinationType:r.wallet_id ? "wallet":"beneficiary", destinationId:r.wallet_id || r.beneficiary_id,
    method:r.fixed_kobo != null ? "fixed":"percent", value:r.fixed_kobo ?? r.basis_points,
    status:r.active ? "active":"paused", blockedReason:r.blocked_reason };
}
function split(s) {
  return { id:s.id, createdAt:s.executed_at, salaryKobo:s.salary_kobo, remainingKobo:s.remaining_kobo,
    trigger:s.trigger === "automatic" ? "auto":s.trigger, status:s.status,
    toWalletsKobo:s.wallet_credited_kobo, toBeneficiariesKobo:s.beneficiary_transferred_kobo,
    pendingKobo:s.beneficiary_pending_kobo,
    totalAllocatedKobo:s.allocations?.reduce((sum,a)=>sum+a.allocated_kobo,0),
    allocations:s.allocations?.map(a=>({priority:a.priority,ruleName:a.rule_name,
      destinationType:a.destination.split(":")[0], destinationName:a.destination.split(":")[1],
      requestedKobo:a.requested_kobo,actualKobo:a.allocated_kobo,status:a.status,skipReason:a.skip_reason})) };
}

export async function moneyApi(path, {method="GET",body}, request, ApiError) {
  const [route,query] = path.split("?");
  const params = new URLSearchParams(query);
  const fail = message => { throw new ApiError([message],400); };
  const post = (url, payload) => request(url,{method:"POST",body:payload});
  const get = method === "GET";
  const match = route.match(/^\/api\/(wallets|beneficiaries|rules|splits)(?:\/([a-f0-9-]{36}))?(?:\/(pause|activate|move|review))?$/i);
  if (route === "/api/beneficiaries/resolve" && method === "POST")
    return post(route, {bank_code:body.bankCode, account_number:body.accountNumber});
  if (route === "/api/beneficiaries/banks" && get)
    return (await request(route)).map(b=>({code:b.bank_code,name:b.bank_name,sandboxTest:b.sandbox_test}));
  if (route === "/api/splits/run-now") {
    if (get) {
      const [payment] = await request(route+"/payments?limit=1");
      if (!payment) return {available:false,message:"No confirmed salary is waiting to be split."};
      const p = await post(route+"/"+payment.payment_id+"/preview");
      return {available:true,receivedAt:payment.recorded_at,preview:{
        paymentId:p.payment_id,reviewHash:p.review_hash,canExecute:p.can_execute,
        salaryKobo:p.salary_kobo,availableKobo:p.available_kobo,remaining:p.remaining_kobo,
        status:p.allocations.length ? "review":"no_active_rules",
        allocations:p.allocations.map(a=>({ruleId:a.rule_id,ruleName:a.name,destinationName:a.label,
          status:a.status==="planned"?"allocated":"skipped",reason:a.status.replaceAll("_"," "),actual:a.planned_kobo}))}};
    }
    if (method==="POST" && body?.confirmed===true && body.preview?.canExecute &&
        /^[a-f0-9-]{36}$/i.test(body.preview.paymentId) && /^[a-f0-9]{64}$/.test(body.preview.reviewHash)) {
      const s = split(await post(route+"/"+body.preview.paymentId+"/confirm",
        {review_hash:body.preview.reviewHash,confirmed:true}));
      return {executionId:s.id,totalAllocated:s.totalAllocatedKobo,remaining:s.remainingKobo};
    }
    fail("Review the salary split before confirming.");
  }
  if (get && route==="/api/rules/preview") {
    const salary = Number(params.get("salaryKobo"));
    if (!Number.isSafeInteger(salary) || salary < 1) fail("Enter a positive amount.");
    const [plan,rules] = await Promise.all([
      post("/api/split-rules/preview",{salary_kobo:salary}), request("/api/split-rules")
    ]);
    const destinations = new Map(rules.map(rule).map(r=>[r.destinationType+":"+r.destinationId,r]));
    return {remaining:plan.remaining_kobo, allocations:plan.allocations.map(a=>{
      const r=destinations.get(a.destination);
      return {ruleId:r?.id ?? a.destination,ruleName:r?.name ?? a.destination,actual:a.planned_kobo,
        status:a.status==="planned"?"allocated":a.status};
    })};
  }
  if (!match) return undefined;
  const [,resource,id,action] = match;
  if (resource==="wallets") {
    if (id && action && method==="POST" && ["move","review"].includes(action)) {
      const url = "/api/wallets/"+id+"/move-to-salary";
      if (action==="review") return post(url+"/preview",{amount_kobo:body.amountKobo});
      const p=body.preview;
      if (!p || p.wallet_id!==id || !p.salary_account_id || p.amount_kobo!==body.amountKobo || body.confirmed!==true)
        fail("Review the wallet and salary account again.");
      const result=await post(url,{amount_kobo:p.amount_kobo,salary_account_id:p.salary_account_id,
        request_id:body.requestId,confirmed:true});
      return {amountKobo:result.amount_kobo,transactionId:result.transaction_id};
    }
    if (!action && get) return id ? wallet(await request(route)) : (await request(route)).map(wallet);
    if (!action && method===(id?"PUT":"POST")) return wallet(await request(route,{method,body:{
      name:body.name,category:body.category,target_amount_kobo:body.targetKobo,description:body.description}}));
  }
  if (resource==="beneficiaries" && !action) {
    const recipient=(b,rules=[])=>({...b,totalSentKobo:b.total_sent_kobo,bankName:b.bank_name,accountName:b.account_name,
      accountNumberMasked:b.account_number,createdAt:b.created_at,paymentEligible:b.payment_eligible,
      ruleId:b.split_rule_id,rule:rules.find(r=>r.id===b.split_rule_id)});
    if (get) {
      const result=await request(route);
      const rows=id?[result]:result;
      const rules=rows.some(b=>b.split_rule_id)?(await request("/api/split-rules")).map(rule):[];
      return id?recipient(result,rules):rows.map(b=>recipient(b,rules));
    }
    if (!id && method==="POST") return recipient(await post(route,{name:body.name,category:body.category,
      bank_code:body.bankCode,account_number:body.accountNumber,narration:body.narration}));
    if (id && method==="DELETE") return request(route,{method});
  }
  if (resource==="rules") {
    const url=route.replace("/api/rules","/api/split-rules");
    if (!action && get) {
      if (id) return rule(await request(url));
      const status=params.get("status");
      return (await request(url)).map(rule).filter(r=>!status || r.status===status);
    }
    if (id && !action && method==="DELETE") return request(url,{method});
    if (id && action==="pause" && method==="POST") return post(url);
    if ((!action && method===(id?"PUT":"POST")) || (id && action==="activate" && method==="POST")) {
      if (!body?.destinationId || !["wallet","beneficiary"].includes(body.destinationType) ||
          !["percent","fixed"].includes(body.method) || (action && body.id!==id))
        fail("Review the rule and its destination again.");
      const input={name:body.name.trim(),priority:body.priority,
        [body.destinationType+"_id"]:body.destinationId,
        [body.method==="fixed"?"fixed_kobo":"basis_points"]:body.value};
      return rule(await request(url,{method,body:input}));
    }
  }
  if (resource==="splits" && get && !action) {
    return id?split(await request("/api/split-history/"+id)):
      {items:(await request("/api/split-history?limit=10")).map(split)};
  }
}
