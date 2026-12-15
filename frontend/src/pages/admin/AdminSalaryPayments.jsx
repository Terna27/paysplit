import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "../../hooks/useApi";
import { naira } from "../../format";
import ErrorBox from "../../components/ErrorBox";
import StatusPill from "../../components/StatusPill";

const dateTime = (iso) => new Intl.DateTimeFormat("en-NG", {
  timeZone: "Africa/Lagos", day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit",
}).format(new Date(iso));

export default function AdminSalaryPayments() {
  const [params,setParams]=useSearchParams();
  const query=new URLSearchParams();
  for(const key of ["uid","start","end","offset"]) if(params.get(key)) query.set(key,params.get(key));
  const offset=Number(query.get("offset") || 0);
  const {data,error,loading,reload}=useApi("/api/admin/salaries?"+query);
  function move(n) { query.set("offset",String(n)); setParams(query); }
  function apply(e) {
    e.preventDefault();
    const values=new FormData(e.currentTarget);
    const next=new URLSearchParams();
    for(const [key,value] of values) if(value) next.set(key,value);
    setParams(next);
  }
  return <div>
    <div className="page-head"><div><h1>Salary Payments</h1><p className="muted">Confirmed sandbox deposits in Lagos time.</p></div></div>
    {params.get("submitted")==="kora" && <p role="status" className="card">
      Kora simulation submitted. Check for a new verified payment below before submitting another deposit.{" "}
      <button className="btn-outline" onClick={reload} disabled={loading}>Refresh payments</button>
    </p>}
    {params.get("paymentReference")?.startsWith("ps-") && <p role="status" className="card">
      Only verified payments appear below. If your reference is missing, refresh before starting another payment.{" "}
      <button className="btn-outline" onClick={reload} disabled={loading}>Refresh payments</button>
    </p>}
    <form key={params.toString()} className="card filters" onSubmit={apply}>
      <label className="field">User ID<input name="uid" defaultValue={query.get("uid") || ""} placeholder="All users"/></label>
      <label className="field">From<input type="date" name="start" defaultValue={query.get("start") || ""}/></label>
      <label className="field">To<input type="date" name="end" defaultValue={query.get("end") || ""}/></label>
      <button className="btn-primary">Apply</button>
      <button className="btn-outline" type="button" onClick={e=>{e.currentTarget.form.reset();setParams({});}}>Reset</button>
    </form>
    {loading && <p>Loading payments…</p>}
    {error && <ErrorBox error={error} onRetry={reload}/>}
    {data && <article className="card">
      {!data.length ? <p className="muted state-box">No payments in this selection.</p> :
        <div className="table-wrap"><table><thead><tr><th>Date</th><th>User ID</th><th>Provider</th><th>Reference</th><th>Status</th><th>Amount</th></tr></thead>
        <tbody>{data.map(p=><tr key={p.id}><td>{dateTime(p.recorded_at)}</td>
          <td><Link to={"/admin/users/"+p.user_id}>{p.user_id}</Link></td><td>{p.provider==="kora_sandbox" ? "Kora" : p.provider==="monnify_card_test" ? "Monnify" : p.provider}</td><td className="payment-ref">{p.reference}</td>
          <td><StatusPill status={p.status}/></td><td>{naira(p.amount_kobo)}</td>
        </tr>)}</tbody></table></div>}
      <div className="card-foot">
        <button className="btn-ghost" disabled={offset<25} onClick={()=>move(offset-25)}>Previous</button>
        <span>Page {1+Math.floor(offset/25)}</span>
        <button className="btn-ghost" disabled={data.length<25} onClick={()=>move(offset+25)}>Next</button>
      </div>
    </article>}
  </div>;
}
